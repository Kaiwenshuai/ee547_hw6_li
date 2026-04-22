Earthquake Data Pipeline
## API Gateway

Base URL:
https://0zuvy6lgbk.execute-api.us-west-2.amazonaws.com

Endpoints

List earthquakes:
GET /earthquakes?start=YYYY-MM-DD&end=YYYY-MM-DD&min_magnitude=n&limit=n

Get single earthquake:
GET /earthquakes/{earthquake_id}


## DynamoDB Schema

Table: earthquakes

Primary Key:

PK: "EQ"
SK: "time_iso#earthquake_id"

GSI:

Name: earthquake_id-index
Partition key: earthquake_id
Schema Design
All records share PK = "EQ" to support global queries
SK uses ISO-8601 time, enabling efficient date range queries
Results are sorted by time using descending order
GSI allows lookup by earthquake_id

## Data Flow

EventBridge (10 min)
→ Fetch Lambda
→ S3 (raw/)
→ Process Lambda
→ DynamoDB
→ API Gateway
→ Query Lambda

## Idempotency

USGS returns the past hour of data, causing overlap.

Each earthquake has a unique earthquake_id, and the DynamoDB key includes it:

SK = time_iso#earthquake_id

Duplicate records overwrite existing items instead of creating new ones.

No duplicate data is stored.