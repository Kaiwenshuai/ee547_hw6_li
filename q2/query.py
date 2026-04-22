import json
import os
from datetime import datetime
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Attr, Key

DYNAMODB_TABLE = os.environ["DYNAMODB_TABLE"]
GSI_NAME = "earthquake_id-index"

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(DYNAMODB_TABLE)


def json_default(obj):
    if isinstance(obj, Decimal):
        if obj == obj.to_integral_value():
            return int(obj)
        return float(obj)
    raise TypeError(f"Type {type(obj)} is not JSON serializable")


def response(status_code, payload):
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(payload, default=json_default),
    }


def parse_date_yyyy_mm_dd(value):
    return datetime.strptime(value, "%Y-%m-%d")


def get_param(params, name, default=None):
    value = params.get(name, default)
    if value is None or value == "":
        return default
    return value


def handle_list(event):
    params = event.get("queryStringParameters") or {}

    start = get_param(params, "start")
    end = get_param(params, "end")

    if not start or not end:
        return response(400, {"error": "start and end are required"})

    try:
        parse_date_yyyy_mm_dd(start)
        parse_date_yyyy_mm_dd(end)
    except Exception:
        return response(400, {"error": "start and end must be valid YYYY-MM-DD dates"})

    try:
        min_magnitude = Decimal(str(get_param(params, "min_magnitude", "0")))
    except Exception:
        return response(400, {"error": "min_magnitude must be a number"})

    try:
        limit = int(get_param(params, "limit", "50"))
    except Exception:
        return response(400, {"error": "limit must be an integer"})

    if limit < 1:
        return response(400, {"error": "limit must be >= 1"})
    if limit > 500:
        limit = 500

    start_key = f"{start}T00:00:00Z"
    end_key = f"{end}T23:59:59Z~"

    items = []
    exclusive_start_key = None

    while len(items) < limit:
        query_kwargs = {
            "KeyConditionExpression": (
                Key("PK").eq("EQ") &
                Key("SK").between(start_key, end_key)
            ),
            "ScanIndexForward": False,
            "FilterExpression": Attr("magnitude").gte(min_magnitude),
            "Limit": min(100, limit - len(items)),
        }

        if exclusive_start_key is not None:
            query_kwargs["ExclusiveStartKey"] = exclusive_start_key

        resp = table.query(**query_kwargs)
        items.extend(resp.get("Items", []))
        exclusive_start_key = resp.get("LastEvaluatedKey")

        if not exclusive_start_key:
            break

    items = items[:limit]

    earthquakes = []
    for item in items:
        earthquakes.append({
            "earthquake_id": item.get("earthquake_id"),
            "magnitude": item.get("magnitude"),
            "place": item.get("place"),
            "time": item.get("time_iso"),
            "latitude": item.get("latitude"),
            "longitude": item.get("longitude"),
            "depth_km": item.get("depth_km"),
        })

    return response(200, {
        "parameters": {
            "start": start,
            "end": end,
            "min_magnitude": float(min_magnitude),
            "limit": limit,
        },
        "earthquakes": earthquakes,
        "count": len(earthquakes),
    })


def handle_get_one(event):
    path_params = event.get("pathParameters") or {}
    earthquake_id = path_params.get("earthquake_id")

    if not earthquake_id:
        raw_path = event.get("rawPath", "")
        parts = raw_path.rstrip("/").split("/")
        if len(parts) >= 3:
            earthquake_id = parts[-1]

    if not earthquake_id:
        return response(400, {"error": "earthquake_id is required"})

    try:
        resp = table.query(
            IndexName=GSI_NAME,
            KeyConditionExpression=Key("earthquake_id").eq(earthquake_id),
            Limit=1,
        )
    except Exception as exc:
        return response(500, {"error": "Query failed", "detail": str(exc)})

    items = resp.get("Items", [])
    if not items:
        return response(404, {
            "error": "Earthquake not found",
            "earthquake_id": earthquake_id,
        })

    item = items[0]

    return response(200, {
        "earthquake_id": item.get("earthquake_id"),
        "magnitude": item.get("magnitude"),
        "mag_type": item.get("mag_type"),
        "place": item.get("place"),
        "time": item.get("time_iso"),
        "latitude": item.get("latitude"),
        "longitude": item.get("longitude"),
        "depth_km": item.get("depth_km"),
        "tsunami": item.get("tsunami"),
        "significance": item.get("significance"),
        "status": item.get("status"),
        "url": item.get("url"),
    })


def lambda_handler(event, context):
    try:
        raw_path = event.get("rawPath", "")

        if raw_path == "/earthquakes":
            return handle_list(event)

        if raw_path.startswith("/earthquakes/"):
            return handle_get_one(event)

        return response(404, {"error": "Not found"})

    except Exception as exc:
        return response(500, {
            "error": "Internal server error",
            "detail": str(exc),
        })