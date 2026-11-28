# Streamline ETL Design Document

## Architecture

Streamline is a batch ETL framework written in Python. Jobs are scheduled by Apache Airflow 2.8 and executed on Apache Spark 3.5. Raw files land in Amazon S3 and curated tables are stored in Snowflake. Data quality checks are implemented with Great Expectations 0.18.

Transformations are expressed in dbt 1.7, which requires Python 3.8 or newer. The metadata catalogue runs on PostgreSQL 15.

## Configuration

```
export STREAMLINE_ENV=production
export AWS_REGION=eu-west-1
streamline run --job daily_sales
```

Each job is defined in a jobs.yaml file. The parameter retries defaults to 2, and max_parallel_tasks controls concurrency.

## Failure Handling

If Spark raises "org.apache.spark.sql.AnalysisException: Table or view not found", the upstream job has not finished. Snowflake errors such as "SQL compilation error: Object does not exist" are retried automatically. A botocore.exceptions.NoCredentialsError means AWS credentials are not configured.
