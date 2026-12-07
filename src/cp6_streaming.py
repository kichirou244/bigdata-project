"""Checkpoint 6 - Structured Streaming cho YouTube Trending Analytics.

Kiến thức sử dụng: Buổi 13 (Kafka/Structured Streaming) + Buổi 14 (Integration & Testing).
Kế thừa: Đồ án 5 (Silver/Gold đã có sẵn).

Luồng:
  Silver Parquet (batch CP5)
    -> Kafka topic (hoặc mô phỏng bằng file stream)
    -> Spark Structured Streaming (consume, transform, aggregate)
    -> Sink: streaming Silver (Parquet append) + Console + batch Gold (Parquet)

Chạy ở chế độ FILE (không cần Kafka server thật):
  .venv\Scripts\python.exe src\cp6_streaming.py --mode file --trigger "5 seconds"

Chạy ở chế độ KAFKA (nếu có server thật):
  .venv\Scripts\python.exe src\cp6_kafka_producer.py --mode stream --limit 5000
  .venv\Scripts\python.exe src\cp6_streaming.py --mode kafka --trigger "5 seconds"
"""
from __future__ import annotations

import argparse
import json
import shutil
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
    load_config,
    read_dim_country,
)

LOG_FILE = ROOT / "logs" / "cp6_streaming.log"
SILVER_DIR = ROOT / "data" / "silver" / "youtube_trending" / "daily"
STREAM_SILVER_DIR = ROOT / "data" / "streaming" / "silver"
STREAM_GOLD_DIR = ROOT / "data" / "streaming" / "gold"
REPORT_DIR = ROOT / "reports"
KAFKA_TOPIC = "youtube-trending-silver"
KAFKA_BOOTSTRAP = "localhost:9092"
SILVER_SCHEMA = StructType([
    StructField("video_id", StringType(), True),
    StructField("trending_date", DateType(), True),
    StructField("title", StringType(), True),
    StructField("channel_title", StringType(), True),
    StructField("category_id", LongType(), True),
    StructField("publish_time", TimestampType(), True),
    StructField("views", LongType(), True),
    StructField("likes", LongType(), True),
    StructField("comment_count", LongType(), True),
    StructField("views_per_hour", DoubleType(), True),
    StructField("publish_hour", LongType(), True),
    StructField("country_code", StringType(), True),
    StructField("country_name", StringType(), True),
    StructField("continent", StringType(), True),
    StructField("year_month", StringType(), True),
    StructField("row_hash", StringType(), True),
    StructField("snapshot_id", StringType(), True),
    StructField("ingested_at", TimestampType(), True),
])


def log(msg: str) -> None:
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} | {msg}"
    print(line)
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def dir_stats(path: Path, suffix: str) -> dict:
    files = [p for p in path.rglob(f"*{suffix}") if p.is_file()]
    return {
        "files": len(files),
        "bytes": sum(p.stat().st_size for p in files),
        "mb": round(sum(p.stat().st_size for p in files) / 1_000_000, 2),
    }


def spark_for_cp6(cfg: dict, app_name: str) -> SparkSession:
    spark = build_spark(cfg)
    spark.sparkContext.setLogLevel("WARN")
    spark.conf.set("spark.sql.parquet.compression.codec", "snappy")
    spark.conf.set("spark.sql.streaming.schemaInference", "true")
    return spark


def read_silver_static(spark: SparkSession) -> DataFrame:
    """Đọc toàn bộ Silver Parquet (dùng cho mode file)."""
    return spark.read.schema(SILVER_SCHEMA).parquet(str(SILVER_DIR))


def read_silver_stream(spark: SparkSession) -> DataFrame:
    """Đọc Silver như stream từ thư mục (fileStream mode)."""
    return (
        spark.readStream
        .schema(SILVER_SCHEMA)
        .option("maxFilesPerTrigger", 10)
        .parquet(str(SILVER_DIR))
    )


def read_kafka_stream(spark: SparkSession) -> DataFrame:
    """Đọc từ Kafka topic."""
    return (
        spark.readStream
        .format("kafka")
        .option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP)
        .option("subscribe", KAFKA_TOPIC)
        .option("startingOffsets", "earliest")
        .load()
    )


def parse_kafka_value(df: DataFrame) -> DataFrame:
    """Parse giá trị JSON từ Kafka value thành cột Silver."""
    json_df = df.select(
        F.from_json(F.col("value").cast("string"), SILVER_SCHEMA).alias("data")
    ).select("data.*")
    return json_df


def transform_streaming(df: DataFrame) -> DataFrame:
    """Áp dụng transform giống Silver: dedup, làm sạch, chuẩn hóa."""
    cleaned = (
        df.filter(
            F.col("video_id").isNotNull()
            & (F.trim(F.col("video_id")) != "")
            & F.col("trending_date").isNotNull()
            & F.col("country_code").isNotNull()
            & (F.col("views") >= 0)
        )
        .withColumn("country_code", F.upper(F.trim(F.col("country_code"))))
        .withColumn("trending_date", F.col("trending_date").cast(DateType()))
        .withColumn("views", F.col("views").cast(LongType()))
        .withColumn("likes", F.coalesce(F.col("likes").cast(LongType()), F.lit(0)))
        .withColumn("comment_count", F.coalesce(F.col("comment_count").cast(LongType()), F.lit(0)))
        .withColumn("views_per_hour", F.col("views_per_hour").cast(DoubleType()))
        .withColumn("year_month", F.date_format(F.col("trending_date"), "yyyy-MM"))
        .dropDuplicates(["video_id", "country_code", "trending_date"])
    )
    return cleaned


def build_streaming_gold(df: DataFrame) -> DataFrame:
    """Aggregate Gold từ streaming Silver: theo trending_date × country_code."""
    return (
        df.groupBy("trending_date", "year_month", "country_code", "country_name", "continent")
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


def write_stream_silver(df: DataFrame, output_dir: Path, trigger: str) -> object:
    """Ghi streaming Silver ra Parquet (append mode)."""
    if output_dir.exists():
        shutil.rmtree(output_dir)
    checkpoint = output_dir.parent / "_checkpoint_silver"
    if checkpoint.exists():
        shutil.rmtree(checkpoint)
    return (
        df.writeStream
        .format("parquet")
        .option("path", str(output_dir))
        .option("checkpointLocation", str(checkpoint))
        .outputMode("append")
        .trigger(processingTime=trigger)
        .start()
    )


def write_stream_console(df: DataFrame, trigger: str) -> object:
    """Ghi streaming ra console (log mỗi micro-batch)."""
    return (
        df.writeStream
        .format("console")
        .option("truncate", "false")
        .option("numRows", 20)
        .outputMode("append")
        .trigger(processingTime=trigger)
        .start()
    )


def write_batch_gold(df: DataFrame, output_dir: Path) -> dict:
    """Tính Gold từ batch DataFrame và ghi ra Parquet (batch mode, không streaming)."""
    if output_dir.exists():
        shutil.rmtree(output_dir)
    gold = build_streaming_gold(df)
    gold.write.mode("overwrite").option("compression", "snappy").parquet(str(output_dir))
    return dir_stats(output_dir, ".parquet")


def run_file_mode(spark: SparkSession, trigger: str, limit_records: int | None) -> dict:
    """Chế độ FILE: đọc Silver như stream, không cần Kafka."""
    log("[STREAM] Chế độ FILE: đọc Silver Parquet như stream")

    # Đọc Silver batch, giới hạn số records để tránh OOM trên local
    silver_static = read_silver_static(spark)
    if limit_records:
        silver_static = silver_static.limit(limit_records)

    # Ghi ra thư mục tạm để stream từ đó (mô phỏng Kafka micro-batch)
    stream_source_dir = ROOT / "data" / "streaming" / "_source"
    if stream_source_dir.exists():
        shutil.rmtree(stream_source_dir)
    silver_static.write.mode("overwrite").option("compression", "snappy").parquet(str(stream_source_dir))

    silver_stream = (
        spark.readStream
        .schema(SILVER_SCHEMA)
        .option("maxFilesPerTrigger", 5)
        .parquet(str(stream_source_dir))
    )
    cleaned = transform_streaming(silver_stream)

    # Ghi streaming Silver (append mode -> Parquet hỗ trợ)
    query_silver = write_stream_silver(cleaned, STREAM_SILVER_DIR, trigger)

    # Ghi console cho Silver (append mode)
    query_console = write_stream_console(cleaned, trigger)

    # Chạy trong một thời gian cố định rồi dừng
    log("[STREAM] Chạy streaming trong tối đa 2 phút ...")
    spark.streams.awaitAnyTermination(timeout=60 * 2)

    # Dừng tất cả query
    for q in [query_silver, query_console]:
        if q is not None and q.isActive:
            q.stop()

    # Sau khi streaming dừng, đọc toàn bộ streaming Silver và tính Gold batch
    log("[STREAM] Tính Gold batch từ streaming Silver đã ghi ...")
    streaming_silver = spark.read.parquet(str(STREAM_SILVER_DIR))
    gold_stats = write_batch_gold(streaming_silver, STREAM_GOLD_DIR)

    # Thu thập thống kê
    silver_stats = dir_stats(STREAM_SILVER_DIR, ".parquet")

    result = {
        "mode": "file",
        "trigger": trigger,
        "limit_records": limit_records,
        "silver_output": silver_stats,
        "gold_output": gold_stats,
        "status": "completed",
    }
    return result


def run_kafka_mode(spark: SparkSession, trigger: str) -> dict:
    """Chế độ KAFKA: đọc từ Kafka topic thật."""
    log("[STREAM] Chế độ KAFKA: đọc từ topic 'youtube-trending-silver'")

    kafka_stream = read_kafka_stream(spark)
    cleaned = transform_streaming(parse_kafka_value(kafka_stream))

    query_silver = write_stream_silver(cleaned, STREAM_SILVER_DIR, trigger)
    query_console = write_stream_console(cleaned, trigger)

    log("[STREAM] Chạy streaming Kafka ...")
    spark.streams.awaitAnyTermination(timeout=60 * 2)

    for q in [query_silver, query_console]:
        if q is not None and q.isActive:
            q.stop()

    log("[STREAM] Tính Gold batch từ streaming Silver đã ghi ...")
    streaming_silver = spark.read.parquet(str(STREAM_SILVER_DIR))
    gold_stats = write_batch_gold(streaming_silver, STREAM_GOLD_DIR)

    silver_stats = dir_stats(STREAM_SILVER_DIR, ".parquet")

    result = {
        "mode": "kafka",
        "trigger": trigger,
        "silver_output": silver_stats,
        "gold_output": gold_stats,
        "status": "completed",
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Checkpoint 6 Structured Streaming")
    parser.add_argument("--mode", default="file", choices=["file", "kafka"])
    parser.add_argument("--trigger", default="5 seconds")
    parser.add_argument("--limit-records", type=int, default=20000, help="Giới hạn số records từ Silver (tránh OOM)")
    parser.add_argument("--config", default="config/config.json")
    args = parser.parse_args()

    cfg = load_config(args.config)
    ensure_hadoop_home()
    spark = spark_for_cp6(cfg, "checkpoint6-youtube-streaming")

    log(f"=== CP6 Streaming mode={args.mode} trigger={args.trigger} spark={spark.version} ===")

    try:
        if args.mode == "file":
            result = run_file_mode(spark, args.trigger, args.limit_records)
        else:
            result = run_kafka_mode(spark, args.trigger)

        (REPORT_DIR / "cp6_streaming_result.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        log(f"[DONE] {json.dumps(result, ensure_ascii=False)}")
        return 0
    finally:
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
