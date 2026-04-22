import json
import os
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import unquote_plus

import boto3

DYNAMODB_TABLE = os.environ["DYNAMODB_TABLE"]

s3 = boto3.client("s3")
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(DYNAMODB_TABLE)


def to_decimal(value):
    return Decimal(str(value))


def iso_from_epoch_ms(ms):
    dt = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def is_valid_feature(feature):
    if not isinstance(feature, dict):
        return False

    props = feature.get("properties") or {}
    geom = feature.get("geometry") or {}
    coords = geom.get("coordinates")

    if props.get("mag") is None:
        return False

    if props.get("type") != "earthquake":
        return False

    if not isinstance(coords, list) or len(coords) < 3:
        return False

    try:
        lon = float(coords[0])
        lat = float(coords[1])
    except Exception:
        return False

    if lat < -90 or lat > 90:
        return False
    if lon < -180 or lon > 180:
        return False

    if feature.get("id") is None:
        return False

    if props.get("time") is None:
        return False

    return True


def lambda_handler(event, context):
    try:
        record = event["Records"][0]
        bucket = record["s3"]["bucket"]["name"]
        key = unquote_plus(record["s3"]["object"]["key"])

        obj = s3.get_object(Bucket=bucket, Key=key)
        raw_body = obj["Body"].read().decode("utf-8")
        payload = json.loads(raw_body)

        features = payload.get("features", [])
        total = len(features)
        written = 0
        skipped = 0

        for feature in features:
            if not is_valid_feature(feature):
                skipped += 1
                continue

            props = feature["properties"]
            coords = feature["geometry"]["coordinates"]

            earthquake_id = feature["id"]
            magnitude = to_decimal(props["mag"])
            mag_type = props.get("magType")
            place = props.get("place")
            time_ms = int(props["time"])
            time_iso = iso_from_epoch_ms(time_ms)
            longitude = to_decimal(coords[0])
            latitude = to_decimal(coords[1])
            depth_km = to_decimal(coords[2])
            tsunami = int(props.get("tsunami", 0))
            significance = int(props.get("sig", 0))
            status = props.get("status")
            url = props.get("url")

            item = {
                "PK": "EQ",
                "SK": f"{time_iso}#{earthquake_id}",
                "earthquake_id": earthquake_id,
                "magnitude": magnitude,
                "mag_type": mag_type,
                "place": place,
                "time": time_ms,
                "time_iso": time_iso,
                "latitude": latitude,
                "longitude": longitude,
                "depth_km": depth_km,
                "tsunami": tsunami,
                "significance": significance,
                "status": status,
                "url": url,
            }

            table.put_item(Item=item)
            written += 1

        print(json.dumps({
            "bucket": bucket,
            "key": key,
            "total_features": total,
            "written": written,
            "skipped": skipped,
        }))

        return {
            "statusCode": 200,
            "body": json.dumps({
                "total_features": total,
                "written": written,
                "skipped": skipped,
            }),
        }

    except Exception as exc:
        print(json.dumps({
            "level": "error",
            "message": "process failed",
            "error": str(exc),
        }))
        return {
            "statusCode": 200,
            "body": json.dumps({"ok": False}),
        }