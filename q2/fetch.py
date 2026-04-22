import json
import os
import urllib.request
from datetime import datetime, timezone

import boto3

S3_BUCKET = os.environ["S3_BUCKET"]
FEED_URL = os.environ.get(
    "FEED_URL",
    "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_hour.geojson",
)

s3 = boto3.client("s3")


def lambda_handler(event, context):
    now = datetime.now(timezone.utc)
    object_key = f"raw/{now.strftime('%Y-%m-%dT%H-%M-%S')}.json"

    try:
        req = urllib.request.Request(
            FEED_URL,
            headers={
                "User-Agent": "aws-lambda-earthquake-pipeline/1.0"
            },
        )

        with urllib.request.urlopen(req, timeout=10) as resp:
            status_code = getattr(resp, "status", resp.getcode())
            body_bytes = resp.read()

        if status_code != 200:
            print(json.dumps({
                "level": "error",
                "message": "USGS returned non-200",
                "status_code": status_code,
                "url": FEED_URL,
            }))
            return {"statusCode": 200, "body": json.dumps({"ok": False})}


        s3.put_object(
            Bucket=S3_BUCKET,
            Key=object_key,
            Body=body_bytes,
            ContentType="application/json",
        )

        feature_count = None
        try:
            payload = json.loads(body_bytes.decode("utf-8"))
            feature_count = len(payload.get("features", []))
        except Exception:
            feature_count = None

        print(json.dumps({
            "timestamp_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "status_code": status_code,
            "bucket": S3_BUCKET,
            "key": object_key,
            "feature_count": feature_count,
        }))

        return {
            "statusCode": 200,
            "body": json.dumps({
                "bucket": S3_BUCKET,
                "key": object_key,
                "feature_count": feature_count,
            }),
        }

    except Exception as exc:
        print(json.dumps({
            "level": "error",
            "message": "fetch failed",
            "error": str(exc),
            "url": FEED_URL,
        }))
        return {"statusCode": 200, "body": json.dumps({"ok": False})}