"""Checkpoint 6 - Kafka Producer cho YouTube Trending Analytics.

Gửi dữ liệu từ Silver Parquet lên Kafka topic (hoặc mô phỏng bằng file JSON nếu không có server Kafka).

Chạy không cần Kafka server thật (khuyến nghị):
  .venv\Scripts\python.exe src\cp6_kafka_producer.py --mode file --limit 5000

Chạy với Kafka thật (nếu có server):
  .venv\Scripts\python.exe src\cp6_kafka_producer.py --mode kafka --limit 5000
"""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from pipeline import ROOT, build_spark, ensure_hadoop_home, load_config

LOG_FILE = ROOT / "logs" / "cp6_kafka_producer.log"
SILVER_DIR = ROOT / "data" / "silver" / "youtube_trending" / "daily"
KAFKA_TOPIC = "youtube-trending-silver"
KAFKA_BOOTSTRAP = "localhost:9092"
MOCK_DIR = ROOT / "data" / "streaming" / "mock_kafka"


def log(msg: str) -> None:
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} | {msg}"
    print(line)
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def spark_for_cp6(cfg: dict) -> SparkSession:
    spark = build_spark(cfg)
    spark.sparkContext.setLogLevel("WARN")
    return spark


def read_silver(spark: SparkSession, limit: int | None) -> object:
    """Đọc Silver Parquet, trả về list dict các record."""
    df = spark.read.parquet(str(SILVER_DIR))
    if limit:
        df = df.limit(limit)
    records = df.toJSON().collect()
    return records


def write_mock_file(records: list) -> dict:
    """Ghi các record ra file JSON (giả lập Kafka topic)."""
    if MOCK_DIR.exists():
        import shutil
        shutil.rmtree(MOCK_DIR)
    MOCK_DIR.mkdir(parents=True, exist_ok=True)
    batch_size = 1000
    total_batches = (len(records) + batch_size - 1) // batch_size
    for i in range(0, len(records), batch_size):
        batch = records[i : i + batch_size]
        batch_file = MOCK_DIR / f"batch_{i // batch_size:04d}.json"
        with batch_file.open("w", encoding="utf-8") as fh:
            for rec in batch:
                fh.write(rec + "\n")
    return {
        "mock_dir": str(MOCK_DIR),
        "total_records": len(records),
        "total_batches": total_batches,
    }


def write_kafka(records: list, spark: SparkSession) -> dict:
    """Gửi records lên Kafka topic thật (nếu có server)."""
    from pyspark.sql import Row

    # Tạo DataFrame từ list JSON strings
    rdd = spark.sparkContext.parallelize(records)
    df = spark.read.json(rdd)

    # Ghi lên Kafka
    df.selectExpr("CAST(video_id AS STRING) AS key", "to_json(struct(*)) AS value").write.format(
        "kafka"
    ).option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP).option("topic", KAFKA_TOPIC).save()

    return {
        "kafka_bootstrap": KAFKA_BOOTSTRAP,
        "topic": KAFKA_TOPIC,
        "total_records": len(records),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Checkpoint 6 Kafka Producer")
    parser.add_argument("--mode", default="file", choices=["file", "kafka"])
    parser.add_argument("--limit", type=int, default=None, help="Số record tối đa gửi")
    parser.add_argument("--config", default="config/config.json")
    args = parser.parse_args()

    cfg = load_config(args.config)
    ensure_hadoop_home()
    spark = spark_for_cp6(cfg)

    log(f"=== CP6 Kafka Producer mode={args.mode} limit={args.limit} spark={spark.version} ===")

    try:
        records = read_silver(spark, args.limit)
        log(f"[PRODUCER] Đọc {len(records)} records từ Silver")

        if args.mode == "file":
            result = write_mock_file(records)
        else:
            result = write_kafka(records, spark)

        (ROOT / "reports" / "cp6_producer_result.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        log(f"[DONE] {json.dumps(result, ensure_ascii=False)}")
        return 0
    finally:
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
