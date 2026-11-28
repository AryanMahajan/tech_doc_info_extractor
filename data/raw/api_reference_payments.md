# PayLink REST API Reference (v2.4)

## Overview

The PayLink API is a RESTful service implemented in Node.js 18 using the Express 4.18 framework. Responses are returned as JSON. The official client SDKs are available for Python, Java, Go and TypeScript. The Python SDK (paylink-python 1.7.0) requires the requests library 2.31 and supports Python 3.8 through Python 3.12.

## Authentication

All requests must include an API key in the Authorization header. Store your key in the PAYLINK_API_KEY environment variable. The SDK reads PAYLINK_BASE_URL to override the default endpoint https://api.paylink.example.com/v2.

## Rate Limits

Each API key is limited to 100 requests per minute. The parameter retry_after indicates how many seconds to wait. Set max_retries to 3 in the client configuration to enable automatic retries.

## Endpoints

POST /v2/payments creates a new payment. GET /v2/payments/{id} retrieves a payment by identifier.

## Errors

| Code | Message |
|------|---------|
| 401 | Unauthorized: invalid API key |
| 404 | Not Found: payment does not exist |
| 429 | Too Many Requests |
| 500 | Internal Server Error |

The Python SDK raises paylink.errors.AuthenticationError when the key is rejected and paylink.errors.RateLimitError when HTTP 429 is returned. A requests.exceptions.Timeout exception is raised if the server does not respond within the configured timeout.

## SDK Installation

Install the SDK with pip install paylink-python. The Java SDK is distributed through Maven and requires Java 11 or higher. The TypeScript SDK can be installed with npm install @paylink/sdk and depends on axios 1.6.

## Changelog

Version 2.4.0 added webhook signatures. Version 2.3.2 fixed a TypeError in the refund handler. The v1 API was deprecated in version 2.0 and is no longer supported.
