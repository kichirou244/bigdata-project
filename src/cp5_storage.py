"""Checkpoint 5 - Storage & Serving cho đề tài YouTube Trending Analytics.

Luồng:
  Bronze (raw CSV + manifest, bất biến)
    -> Silver (Parquet sạch, grain video_id x country x trending_date)
    -> Gold (4 bảng KPI: daily_country, daily_channel, channel_monthly, video_lifetime)
    -> Serving (Spark SQL trên Gold)
    -> Benchmark CSV vs Parquet (cùng dataset, cùng query, >= 3 lần)
    -> Quality gate + rerun

Chạy nhanh (tái sử dụng output Checkpoint 3/4):
  python src/cp5_storage.py --stage all --source processed

Chạy lại từ raw (tốn ~5-8 phút):
  python src/cp5_storage.py --stage all --source raw

Các stage riêng:
  --stage silver | gold | quality | serving | benchmark | rerun
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from pyspark import StorageLevel
from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql.types import (
    DateType,
    DoubleType,
    LongType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)

from pipeline import (
    ROOT,
    build_spark,
    ensure_hadoop_home,
    join_trending_country,
    load_config,
    read_dim_country,
    read_trending_raw,
    transform_trending,
)

LOG_FILE = ROOT / "logs" / "cp5_storage.log"
SILVER_DIR = ROOT / "data" / "silver" / "youtube_trending" / "daily"
GOLD_DIR = ROOT / "data" / "gold" / "youtube_trending"
RERUN_GOLD_DIR = ROOT / "data" / "gold" / "_rerun"
BENCH_DIR = ROOT / "data" / "benchmark5"
REPORT_DIR = ROOT / "reports"
SERVE_MONTH = "2025-01"
SERVE_COUNTRY = "US"


def log(msg: str) -> None:
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} | {msg}"
    print(line)
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def latest_bronze_manifest() -> dict:
    manifests = sorted(
        (ROOT / "data" / "raw" / "youtube_trending").glob("ingest_date=*/run_*/manifest.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not manifests:
        return {}
    return json.loads(manifests[0].read_text(encoding="utf-8"))


def dir_stats(path: Path, suffix: str) -> dict:
    files = [p for p in path.rglob(f"*{suffix}") if p.is_file()]
    return {
        "files": len(files),
        "bytes": sum(p.stat().st_size for p in files),
        "mb": round(sum(p.stat().st_size for p in files) / 1_000_000, 2),
    }


def spark_for_cp5(cfg: dict) -> SparkSession:
    # build_spark đã set local[*], driver memory, shuffle partitions, timezone UTC
    spark = build_spark(cfg)
    spark.sparkContext.setLogLevel("WARN")
    spark.conf.set("spark.sql.parquet.compression.codec", "snappy")
    spark.conf.set("spark.sql.sources.partitionOverwriteMode", "dynamic")
    return spark


# ---------------------------------------------------------------------------
# SILVER
# ---------------------------------------------------------------------------

def silver_from_raw(spark: SparkSession, raw_dir: Path, dim_path: Path, limit_chunks: int | None) -> tuple[DataFrame, dict]:
    if limit_chunks:
        targets = sorted(raw_dir.glob("chunk_*.csv"))[:limit_chunks]
        raw_df = read_trending_raw(spark, targets)
    else:
        raw_df = read_trending_raw(spark, raw_dir)
    input_rows = raw_df.count()

    dim_df = read_dim_country(spark, dim_path)
    clean = transform_trending(raw_df)
    clean_rows = clean.count()
    joined = join_trending_country(clean, dim_df)
    return joined, {
        "input_rows": input_rows,
        "accepted_rows": clean_rows,
        "rejected_rows": input_rows - clean_rows,
        "source": f"raw:{raw_dir}",
    }


def silver_from_processed(spark: SparkSession, processed_dir: Path, dim_path: Path) -> tuple[DataFrame, dict]:
    df = spark.read.parquet(str(processed_dir))
    # CP3 daily dùng tên region; chuẩn hóa về country_code
    if "region" in df.columns and "country" not in df.columns:
        df = df.withColumnRenamed("region", "country")
    if "trending_dt" not in df.columns:
        df = df.withColumn("trending_dt", F.to_date("trending_date", "yyyy-MM-dd"))
    if "publish_dt" not in df.columns and "publish_time" in df.columns:
        df = df.withColumn("publish_dt", F.to_timestamp("publish_time"))
    if "row_hash" not in df.columns:
        df = df.withColumn(
            "row_hash",
            F.sha2(
                F.concat_ws(
                    "||",
                    F.coalesce(F.col("video_id"), F.lit("")),
                    F.coalesce(F.col("country"), F.lit("")),
                    F.coalesce(F.col("trending_dt").cast("string"), F.lit("")),
                    F.coalesce(F.col("views").cast("string"), F.lit("0")),
                    F.coalesce(F.col("likes").cast("string"), F.lit("0")),
                    F.coalesce(F.col("comment_count").cast("string"), F.lit("0")),
                ),
                256,
            ),
        )
    dim_df = read_dim_country(spark, dim_path)
    joined = join_trending_country(df, dim_df)
    accepted = joined.count()
    manifest = latest_bronze_manifest()
    input_rows = int(manifest.get("records") or accepted)
    return joined, {
        "input_rows": input_rows,
        "accepted_rows": accepted,
        "rejected_rows": input_rows - accepted,
        "source": f"processed:{processed_dir}",
    }


def build_silver(spark: SparkSession, args, cfg: dict) -> dict:
    dim_path = ROOT / cfg["dim_country_path"]
    if args.source == "raw":
        raw_dir = ROOT / args.raw_dir
        joined, metrics = silver_from_raw(spark, raw_dir, dim_path, args.limit_chunks)
    else:
        joined, metrics = silver_from_processed(spark, ROOT / args.processed_dir, dim_path)

    joined = joined.persist(StorageLevel.DISK_ONLY)

    manifest = latest_bronze_manifest()
    snapshot_id = manifest.get("run_id", "unknown")
    ingested_at = manifest.get("ingested_at_utc", datetime.now(timezone.utc).isoformat(timespec="seconds"))

    silver = (
        joined.select(
            F.col("video_id").cast(StringType()).alias("video_id"),
            F.col("trending_dt").cast(DateType()).alias("trending_date"),
            F.col("title").cast(StringType()).alias("title"),
            F.col("channel_title").cast(StringType()).alias("channel_title"),
            F.col("publish_dt").cast(TimestampType()).alias("publish_time"),
            F.col("views").cast(LongType()).alias("views"),
            F.coalesce(F.col("likes").cast(LongType()), F.lit(0)).alias("likes"),
            F.coalesce(F.col("comment_count").cast(LongType()), F.lit(0)).alias("comment_count"),
            F.col("views_per_hour").cast(DoubleType()).alias("views_per_hour"),
            F.coalesce(F.col("publish_hour").cast(LongType()), F.hour("publish_dt")).alias("publish_hour"),
            F.upper(F.trim(F.col("country"))).alias("country_code"),
            F.col("country_name").cast(StringType()).alias("country_name"),
            F.col("continent").cast(StringType()).alias("continent"),
            F.date_format("trending_dt", "yyyy-MM").alias("year_month"),
            F.col("row_hash").cast(StringType()).alias("row_hash"),
            F.lit(snapshot_id).alias("snapshot_id"),
            F.coalesce(
                F.to_timestamp(F.lit(ingested_at), "yyyy-MM-dd'T'HH:mm:ssXXX"),
                F.current_timestamp(),
            ).alias("ingested_at"),
        )
        .filter(
            F.col("video_id").isNotNull()
            & (F.trim(F.col("video_id")) != "")
            & F.col("trending_date").isNotNull()
            & F.col("country_code").isNotNull()
            & (F.col("views") >= 0)
        )
        .dropDuplicates(["video_id", "country_code", "trending_date"])
    )

    silver = silver.repartition(F.col("year_month"))
    if SILVER_DIR.exists():
        shutil.rmtree(SILVER_DIR)
    (
        silver.write.mode("overwrite")
        .option("maxRecordsPerFile", 2_000_000)
        .partitionBy("year_month")
        .parquet(str(SILVER_DIR))
    )

    saved = spark.read.parquet(str(SILVER_DIR))
    stats_row = saved.agg(
        F.count(F.lit(1)).alias("rows"),
        F.countDistinct("country_code").alias("countries"),
        F.min("trending_date").alias("min_date"),
        F.max("trending_date").alias("max_date"),
    ).first()
    metrics.update(
        {
            "silver_dir": str(SILVER_DIR),
            "silver_stats": dir_stats(SILVER_DIR, ".parquet"),
            "snapshot_id": snapshot_id,
            "ingested_at_utc": ingested_at,
            "rows": stats_row["rows"],
            "distinct_countries": stats_row["countries"],
            "min_date": str(stats_row["min_date"]),
            "max_date": str(stats_row["max_date"]),
        }
    )
    log(f"[SILVER] {json.dumps(metrics, ensure_ascii=False)}")
    joined.unpersist()
    return metrics


# ---------------------------------------------------------------------------
# GOLD
# ---------------------------------------------------------------------------

def write_gold(df: DataFrame, name: str, gold_dir: Path, partition_by: str | None = None) -> dict:
    out = gold_dir / name
    if out.exists():
        shutil.rmtree(out)
    if partition_by:
        df = df.repartition(F.col(partition_by))
        (
            df.write.mode("overwrite")
            .option("maxRecordsPerFile", 2_000_000)
            .partitionBy(partition_by)
            .parquet(str(out))
        )
    else:
        df = df.repartition(8)
        (df.write.mode("overwrite").parquet(str(out)))
    stats = dir_stats(out, ".parquet")
    log(f"[GOLD] {name}: {stats}")
    return {"path": str(out), **stats}


def build_gold(spark: SparkSession, gold_dir: Path) -> dict:
    silver = spark.read.parquet(str(SILVER_DIR)).persist(StorageLevel.DISK_ONLY)
    try:
        base = silver.filter(F.col("country_name").isNotNull() & F.col("continent").isNotNull())

        daily_country = (
            base.groupBy("trending_date", "year_month", "country_code", "country_name", "continent")
            .agg(
                F.countDistinct("video_id").alias("unique_videos"),
                F.count(F.lit(1)).alias("snapshots"),
                F.sum("views").alias("total_views"),
                F.sum("likes").alias("total_likes"),
                F.sum("comment_count").alias("total_comments"),
                F.round(F.avg("views_per_hour"), 2).alias("avg_views_per_hour"),
                F.round(F.max("views_per_hour"), 2).alias("peak_views_per_hour"),
            )
            .withColumn(
                "engagement_rate",
                F.when(F.col("total_views") > 0,
                       F.round((F.col("total_likes") + F.col("total_comments")) / F.col("total_views"), 6))
                .otherwise(F.lit(0.0)),
            )
        )

        daily_channel = (
            base.groupBy("trending_date", "year_month", "country_code", "country_name", "continent", "channel_title")
            .agg(
                F.countDistinct("video_id").alias("unique_videos"),
                F.count(F.lit(1)).alias("snapshots"),
                F.sum("views").alias("total_views"),
                F.sum("likes").alias("total_likes"),
                F.sum("comment_count").alias("total_comments"),
                F.round(F.avg("views_per_hour"), 2).alias("avg_views_per_hour"),
                F.round(F.max("views_per_hour"), 2).alias("peak_views_per_hour"),
            )
            .withColumn(
                "engagement_rate",
                F.when(F.col("total_views") > 0,
                       F.round((F.col("total_likes") + F.col("total_comments")) / F.col("total_views"), 6))
                .otherwise(F.lit(0.0)),
            )
        )

        # Channel monthly: mỗi video lấy max views trong tháng (tránh cộng dồn snapshot)
        video_month = (
            base.groupBy("year_month", "country_code", "country_name", "continent", "channel_title", "video_id")
            .agg(
                F.max("views").alias("video_month_views"),
                F.countDistinct("trending_date").alias("retention_days"),
                F.round(F.avg("views_per_hour"), 2).alias("avg_views_per_hour"),
            )
        )
        channel_monthly = (
            video_month.groupBy("year_month", "country_code", "country_name", "continent", "channel_title")
            .agg(
                F.countDistinct("video_id").alias("unique_videos"),
                F.sum("video_month_views").alias("monthly_views"),
                F.round(F.avg("retention_days"), 2).alias("avg_retention_days"),
                F.round(F.avg("avg_views_per_hour"), 2).alias("avg_views_per_hour"),
                F.max("video_month_views").alias("top_video_views"),
            )
        )

        video_lifetime = (
            base.groupBy("video_id", "country_code", "country_name", "continent")
            .agg(
                F.min("trending_date").alias("first_trending_date"),
                F.max("trending_date").alias("last_trending_date"),
                F.countDistinct("trending_date").alias("retention_days"),
                F.count(F.lit(1)).alias("snapshots"),
                F.max("views").alias("peak_views"),
                F.round(F.avg("views_per_hour"), 2).alias("avg_views_per_hour"),
                F.first("title", ignorenulls=True).alias("title"),
                F.first("channel_title", ignorenulls=True).alias("channel_title"),
            )
        )

        outputs = {
            "daily_country": write_gold(daily_country, "daily_country", gold_dir, "year_month"),
            "daily_channel": write_gold(daily_channel, "daily_channel", gold_dir, "year_month"),
            "channel_monthly": write_gold(channel_monthly, "channel_monthly", gold_dir, "year_month"),
            "video_lifetime": write_gold(video_lifetime, "video_lifetime", gold_dir, None),
        }
        return outputs
    finally:
        silver.unpersist()


def write_contract() -> None:
    contract = {
        "dataset": "youtube_trending",
        "snapshot": latest_bronze_manifest().get("run_id"),
        "layers": {
            "bronze": {
                "path": "data/raw/youtube_trending/ingest_date=2026-10-20/run_20261020T143013Z",
                "grain": "1 dòng CSV gốc (có thể multi-line trong description)",
                "rule": "raw bất biến, có manifest + sha256",
            },
            "silver": {
                "path": "data/silver/youtube_trending/daily",
                "grain": "1 video_id x 1 country_code x 1 trending_date",
                "key": ["video_id", "country_code", "trending_date"],
                "partition": "year_month",
                "format": "Parquet + Snappy",
                "quality": "views >= 0, video_id/date/country not null, dedup theo key",
            },
            "gold": {
                "daily_country": "1 trending_date x 1 country_code",
                "daily_channel": "1 trending_date x 1 country_code x 1 channel_title",
                "channel_monthly": "1 year_month x 1 country_code x 1 channel_title",
                "video_lifetime": "1 video_id x 1 country_code",
            },
        },
        "kpi": {
            "total_views": "SUM(views) trên Silver đã dedup (mỗi video/day 1 dòng) — không cộng dồn nhiều snapshot trùng",
            "unique_videos": "COUNT(DISTINCT video_id)",
            "engagement_rate": "(total_likes + total_comments) / total_views",
            "views_per_hour": "delta_views / delta_hours giữa 2 snapshot liên tiếp của cùng video/country",
            "monthly_views": "SUM(max(views) của từng video trong tháng) — tránh double count snapshot",
            "retention_days": "COUNT(DISTINCT trending_date) video xuất hiện trong trending",
        },
        "freshness": "batch theo snapshot ngày; Gold cập nhật khi chạy lại pipeline",
    }
    (GOLD_DIR / "_contract.json").write_text(json.dumps(contract, indent=2, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------------------
# QUALITY
# ---------------------------------------------------------------------------

def build_quality(spark: SparkSession, silver_metrics: dict) -> dict:
    silver = spark.read.parquet(str(SILVER_DIR))
    rows = silver.count()
    key_dups = (
        silver.groupBy("video_id", "country_code", "trending_date")
        .count()
        .filter(F.col("count") > 1)
        .count()
    )
    nulls = silver.agg(
        F.sum(F.when(F.col("video_id").isNull(), 1).otherwise(0)).alias("video_id"),
        F.sum(F.when(F.col("trending_date").isNull(), 1).otherwise(0)).alias("trending_date"),
        F.sum(F.when(F.col("country_code").isNull(), 1).otherwise(0)).alias("country_code"),
        F.sum(F.when(F.col("views").isNull(), 1).otherwise(0)).alias("views"),
    ).first().asDict()
    unmatched = silver.filter(F.col("country_name").isNull()).count()

    gold_daily = spark.read.parquet(str(GOLD_DIR / "daily_country"))
    gold_views = gold_daily.agg(F.sum("total_views")).first()[0]
    silver_views = silver.agg(F.sum("views")).first()[0]
    gold_daily_rows = gold_daily.count()
    gold_daily_keys = gold_daily.select("trending_date", "country_code").distinct().count()

    gold_channel = spark.read.parquet(str(GOLD_DIR / "daily_channel"))
    chan_keys = gold_channel.select("trending_date", "country_code", "channel_title").distinct().count()
    chan_rows = gold_channel.count()

    quality = {
        "snapshot": latest_bronze_manifest().get("run_id"),
        "input_rows": silver_metrics.get("input_rows"),
        "accepted_rows": silver_metrics.get("accepted_rows"),
        "rejected_rows": silver_metrics.get("rejected_rows"),
        "reconciliation_input_ok": (
            silver_metrics.get("input_rows") == silver_metrics.get("accepted_rows") + silver_metrics.get("rejected_rows")
        ),
        "silver_rows": rows,
        "silver_duplicate_keys": key_dups,
        "silver_key_unique": key_dups == 0,
        "silver_nulls": nulls,
        "silver_unmatched_country": unmatched,
        "silver_total_views": silver_views,
        "gold_daily_rows": gold_daily_rows,
        "gold_daily_distinct_keys": gold_daily_keys,
        "gold_daily_grain_unique": gold_daily_rows == gold_daily_keys,
        "gold_channel_rows": chan_rows,
        "gold_channel_distinct_keys": chan_keys,
        "gold_channel_grain_unique": chan_rows == chan_keys,
        "gold_total_views": gold_views,
        "gold_vs_silver_views_equal": gold_views == silver_views,
        "gold_vs_silver_delta": (gold_views or 0) - (silver_views or 0),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    (REPORT_DIR / "cp5_quality.json").write_text(json.dumps(quality, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [
        "# Quality report — Checkpoint 5",
        "",
        f"- Snapshot: `{quality['snapshot']}`",
        f"- Input = accepted + rejected: `{quality['input_rows']:,} = {quality['accepted_rows']:,} + {quality['rejected_rows']:,}` → **{'PASS' if quality['reconciliation_input_ok'] else 'FAIL'}**",
        f"- Silver rows: `{rows:,}`; duplicate business key: `{key_dups}` → **{'PASS' if key_dups == 0 else 'FAIL'}**",
        f"- Null khóa: `{nulls}`",
        f"- Unmatched country dimension: `{unmatched}`",
        f"- Gold daily_country grain unique: `{gold_daily_rows:,} = {gold_daily_keys:,}` → **{'PASS' if quality['gold_daily_grain_unique'] else 'FAIL'}**",
        f"- Gold daily_channel grain unique: `{chan_rows:,} = {chan_keys:,}` → **{'PASS' if quality['gold_channel_grain_unique'] else 'FAIL'}**",
        f"- Tổng views Silver = Gold: `{silver_views:,} = {gold_views:,}` → **{'PASS' if quality['gold_vs_silver_views_equal'] else 'FAIL'}**",
        "",
        "## Quy tắc kiểm tra",
        "- Silver: 1 dòng = 1 `video_id × country_code × trending_date`; đã dedup.",
        "- Gold: tổng `total_views` phải khớp Silver vì mỗi video/day chỉ còn 1 snapshot.",
        "- `views` là snapshot tích lũy; không cộng dồn nhiều snapshot của cùng video trong cùng ngày.",
    ]
    (REPORT_DIR / "cp5_quality.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"[QUALITY] {json.dumps(quality, ensure_ascii=False)}")
    return quality


# ---------------------------------------------------------------------------
# SERVING
# ---------------------------------------------------------------------------

def serving_queries(month: str, country: str) -> dict:
    return {
    "market_overview": f"""
        SELECT country_name, SUM(total_views) AS total_views,
               SUM(snapshots) AS snapshots, SUM(unique_videos) AS video_days,
               ROUND(AVG(engagement_rate), 6) AS avg_engagement_rate
        FROM daily_country
        WHERE year_month = '{month}'
        GROUP BY country_name
        ORDER BY total_views DESC
        LIMIT 10
    """,
    "top_channels": f"""
        SELECT country_name, channel_title, SUM(total_views) AS total_views,
               SUM(unique_videos) AS video_days, ROUND(AVG(engagement_rate), 6) AS avg_engagement_rate
        FROM daily_channel
        WHERE year_month = '{month}' AND country_code = '{country}'
        GROUP BY country_name, channel_title
        ORDER BY total_views DESC
        LIMIT 10
    """,
    "top_retention_videos": f"""
        SELECT video_id, title, channel_title, retention_days, peak_views, avg_views_per_hour
        FROM video_lifetime
        WHERE country_code = '{country}'
        ORDER BY retention_days DESC, peak_views DESC
        LIMIT 10
    """,
    }


def run_serving(spark: SparkSession) -> dict:
    for name in ("daily_country", "daily_channel", "channel_monthly", "video_lifetime"):
        spark.read.parquet(str(GOLD_DIR / name)).createOrReplaceTempView(name)

    # Chọn kỳ phục vụ theo dữ liệu thực tế (tháng mới nhất) thay vì hard-code
    month = spark.sql("SELECT MAX(year_month) FROM daily_country").first()[0] or SERVE_MONTH
    country = SERVE_COUNTRY
    if spark.sql(f"SELECT COUNT(*) FROM daily_country WHERE country_code='{country}'").first()[0] == 0:
        country = spark.sql("SELECT country_code FROM daily_country GROUP BY country_code ORDER BY COUNT(*) DESC LIMIT 1").first()[0]
    queries = serving_queries(month, country)

    results = {"serve_month": month, "serve_country": country, "queries": {}}
    for name, sql in queries.items():
        times = []
        df = None
        for _ in range(3):
            t0 = time.perf_counter()
            df = spark.sql(sql)
            rows = df.collect()
            times.append(round(time.perf_counter() - t0, 4))
        out = REPORT_DIR / f"cp5_serving_{name}.csv"
        import csv as _csv
        with out.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = _csv.writer(fh)
            writer.writerow(df.columns)
            for row in rows:
                writer.writerow(["" if v is None else v for v in row])
        results["queries"][name] = {
            "sql": " ".join(sql.split()),
            "runs_seconds": times,
            "median_seconds": round(statistics.median(times), 4),
            "rows": len(rows),
            "output_csv": str(out),
        }
        log(f"[SERVE] {name}: median={results['queries'][name]['median_seconds']}s rows={len(rows)}")
    (REPORT_DIR / "cp5_serving.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    (REPORT_DIR / "cp5_serving.sql").write_text(
        "\n\n".join(f"-- {k}\n{v.strip()}" for k, v in queries.items()) + "\n",
        encoding="utf-8",
    )
    return results


# ---------------------------------------------------------------------------
# BENCHMARK
# ---------------------------------------------------------------------------

BENCH_COLS = [
    "video_id", "trending_date", "year_month", "country_code", "country_name",
    "continent", "views", "likes", "comment_count", "views_per_hour",
]

BENCH_SCHEMA = StructType([
    StructField("video_id", StringType(), True),
    StructField("trending_date", DateType(), True),
    StructField("year_month", StringType(), True),
    StructField("country_code", StringType(), True),
    StructField("country_name", StringType(), True),
    StructField("continent", StringType(), True),
    StructField("views", LongType(), True),
    StructField("likes", LongType(), True),
    StructField("comment_count", LongType(), True),
    StructField("views_per_hour", DoubleType(), True),
])

BENCH_SQL = """
    SELECT country_code,
           COUNT(*) AS snapshots,
           SUM(views) AS total_views,
           ROUND(AVG(views_per_hour), 2) AS avg_views_per_hour
    FROM bench
    WHERE year_month = '{month}'
    GROUP BY country_code
    ORDER BY total_views DESC
"""


def _read_bench_csv(path: Path) -> DataFrame:
    return (
        SparkSession.getActiveSession()
        .read.schema(BENCH_SCHEMA)
        .option("header", True)
        .csv(str(path))
    )


def _bench_one(spark: SparkSession, df: DataFrame, view_name: str, sql: str) -> tuple[list[tuple], float]:
    df.createOrReplaceTempView(view_name)
    t0 = time.perf_counter()
    rows = spark.sql(sql).collect()
    elapsed = round(time.perf_counter() - t0, 4)
    return [tuple(r) for r in rows], elapsed


def build_benchmark(spark: SparkSession) -> dict:
    silver = spark.read.parquet(str(SILVER_DIR)).select(*BENCH_COLS)
    base = silver.repartition(8)
    month = silver.agg(F.max("year_month")).first()[0] or SERVE_MONTH
    bench_sql = BENCH_SQL.format(month=month)

    csv_dir = BENCH_DIR / "csv"
    pq_dir = BENCH_DIR / "parquet"
    part_dir = BENCH_DIR / "partitioned_parquet"
    for d in (csv_dir, pq_dir, part_dir):
        if d.exists():
            shutil.rmtree(d)

    log("[BENCH] ghi CSV / Parquet / Partitioned Parquet ...")
    base.write.mode("overwrite").option("header", True).csv(str(csv_dir))
    base.write.mode("overwrite").parquet(str(pq_dir))
    silver.repartition(F.col("year_month")).write.mode("overwrite").partitionBy("year_month").parquet(str(part_dir))

    csv_df = _read_bench_csv(csv_dir)
    pq_df = spark.read.parquet(str(pq_dir))
    part_df = spark.read.parquet(str(part_dir))

    # warm-up
    _bench_one(spark, csv_df, "bench", bench_sql)
    _bench_one(spark, pq_df, "bench", bench_sql)
    _bench_one(spark, part_df, "bench", bench_sql)

    runs = {"csv": [], "parquet": [], "partitioned_parquet": []}
    results = {}
    order = ["csv", "parquet", "partitioned_parquet"]
    for round_no in range(3):
        seq = order if round_no % 2 == 0 else list(reversed(order))
        for name in seq:
            df = {"csv": csv_df, "parquet": pq_df, "partitioned_parquet": part_df}[name]
            rows, elapsed = _bench_one(spark, df, "bench", bench_sql)
            runs[name].append(elapsed)
            results[name] = rows

    # correctness: so sánh tập kết quả (float làm tròn 2)
    def norm(rows):
        return sorted((r[0], r[1], r[2], round(float(r[3] or 0), 2)) for r in rows)

    base_norm = norm(results["csv"])
    correctness = {
        "csv_vs_parquet": base_norm == norm(results["parquet"]),
        "csv_vs_partitioned": base_norm == norm(results["partitioned_parquet"]),
    }

    stats = {
        "csv": dir_stats(csv_dir, ".csv"),
        "parquet": dir_stats(pq_dir, ".parquet"),
        "partitioned_parquet": dir_stats(part_dir, ".parquet"),
    }
    medians = {k: round(statistics.median(v), 4) for k, v in runs.items()}
    summary = {
        "protocol": {
            "same_dataset": f"Silver {len(BENCH_COLS)} cột, cùng snapshot",
            "query": " ".join(bench_sql.split()),
            "filter": f"year_month={month}",
            "spark": spark.version,
            "master": "local[*]",
            "shuffle_partitions": spark.conf.get("spark.sql.shuffle.partitions"),
            "warmup": 1,
            "runs_per_format": 3,
            "order": "luân phiên xuôi/ngược",
        },
        "sizes": stats,
        "runs_seconds": runs,
        "median_seconds": medians,
        "correctness": correctness,
        "storage_saving_pct_csv_vs_parquet": round(
            (stats["csv"]["bytes"] - stats["parquet"]["bytes"]) / stats["csv"]["bytes"] * 100, 2
        ),
        "speedup_csv_over_parquet": round(medians["csv"] / medians["parquet"], 2),
        "speedup_csv_over_partitioned": round(medians["csv"] / medians["partitioned_parquet"], 2),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

    # explain
    csv_df.createOrReplaceTempView("bench")
    (REPORT_DIR / "cp5_explain_csv.txt").write_text(
        spark.sql(bench_sql)._jdf.queryExecution().explainString(
            spark._jvm.org.apache.spark.sql.execution.ExplainMode.fromString("formatted")
        ),
        encoding="utf-8",
    )
    pq_df.createOrReplaceTempView("bench")
    (REPORT_DIR / "cp5_explain_parquet.txt").write_text(
        spark.sql(bench_sql)._jdf.queryExecution().explainString(
            spark._jvm.org.apache.spark.sql.execution.ExplainMode.fromString("formatted")
        ),
        encoding="utf-8",
    )
    part_df.createOrReplaceTempView("bench")
    (REPORT_DIR / "cp5_explain_partitioned.txt").write_text(
        spark.sql(bench_sql)._jdf.queryExecution().explainString(
            spark._jvm.org.apache.spark.sql.execution.ExplainMode.fromString("formatted")
        ),
        encoding="utf-8",
    )

    (REPORT_DIR / "cp5_benchmark.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = [
        "format,bytes,files,run1_s,run2_s,run3_s,median_s",
        f"csv,{stats['csv']['bytes']},{stats['csv']['files']},{runs['csv'][0]},{runs['csv'][1]},{runs['csv'][2]},{medians['csv']}",
        f"parquet,{stats['parquet']['bytes']},{stats['parquet']['files']},{runs['parquet'][0]},{runs['parquet'][1]},{runs['parquet'][2]},{medians['parquet']}",
        f"partitioned_parquet,{stats['partitioned_parquet']['bytes']},{stats['partitioned_parquet']['files']},{runs['partitioned_parquet'][0]},{runs['partitioned_parquet'][1]},{runs['partitioned_parquet'][2]},{medians['partitioned_parquet']}",
    ]
    (REPORT_DIR / "cp5_benchmark.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"[BENCH] {json.dumps(summary, ensure_ascii=False)}")
    return summary


# ---------------------------------------------------------------------------
# RERUN
# ---------------------------------------------------------------------------

def rerun_check(spark: SparkSession) -> dict:
    log("[RERUN] rebuild Gold vào thư mục _rerun ...")
    if RERUN_GOLD_DIR.exists():
        shutil.rmtree(RERUN_GOLD_DIR)
    build_gold(spark, RERUN_GOLD_DIR)
    tables = ["daily_country", "daily_channel", "channel_monthly", "video_lifetime"]
    report = {}
    for t in tables:
        a = spark.read.parquet(str(GOLD_DIR / t))
        b = spark.read.parquet(str(RERUN_GOLD_DIR / t))
        a_count, b_count = a.count(), b.count()
        diff_ab = a.exceptAll(b).count()
        diff_ba = b.exceptAll(a).count()
        report[t] = {
            "rows_main": a_count,
            "rows_rerun": b_count,
            "rows_equal": a_count == b_count,
            "diff_main_minus_rerun": diff_ab,
            "diff_rerun_minus_main": diff_ba,
            "logic_equal": a_count == b_count and diff_ab == 0 and diff_ba == 0,
        }
    report["all_equal"] = all(v.get("logic_equal") for k, v in report.items() if isinstance(v, dict))
    (REPORT_DIR / "cp5_rerun.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"[RERUN] {json.dumps(report, ensure_ascii=False)}")
    return report


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description="Checkpoint 5 Storage & Serving")
    parser.add_argument("--stage", default="all", choices=["all", "silver", "gold", "quality", "serving", "benchmark", "rerun"])
    parser.add_argument("--source", default="processed", choices=["processed", "raw"])
    parser.add_argument("--raw-dir", default="data/work/split/trending_yt_videos_113_countries")
    parser.add_argument("--processed-dir", default="data/processed/youtube_trending/daily")
    parser.add_argument("--limit-chunks", type=int, default=None)
    parser.add_argument("--config", default="config/config.json")
    args = parser.parse_args()

    cfg = load_config(args.config)
    ensure_hadoop_home()
    spark = spark_for_cp5(cfg)
    log(f"=== CP5 stage={args.stage} source={args.source} spark={spark.version} ===")

    metrics_path = REPORT_DIR / "cp5_silver_metrics.json"
    try:
        if args.stage in ("all", "silver"):
            metrics = build_silver(spark, args, cfg)
            REPORT_DIR.mkdir(parents=True, exist_ok=True)
            metrics_path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
        else:
            metrics = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.exists() else {}

        if args.stage in ("all", "gold"):
            gold = build_gold(spark, GOLD_DIR)
            write_contract()
            (REPORT_DIR / "cp5_gold_metrics.json").write_text(json.dumps(gold, indent=2, ensure_ascii=False), encoding="utf-8")

        if args.stage in ("all", "quality"):
            build_quality(spark, metrics)

        if args.stage in ("all", "serving"):
            run_serving(spark)

        if args.stage in ("all", "benchmark"):
            build_benchmark(spark)

        if args.stage == "rerun":
            rerun_check(spark)

        log("[DONE]")
        return 0
    finally:
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
