# OrderHub Release Notes

## OrderHub 5.2.0

OrderHub 5.2.0 upgrades the service to Spring Boot 3.2 and now requires Java 21. The persistence layer uses Hibernate 6.4 on top of PostgreSQL 16. Message publishing moved from RabbitMQ to Apache Kafka 3.7.

### Breaking changes

- OrderHub is no longer compatible with Java 11.
- The property orderhub.cache.ttl was renamed to orderhub.cache.expiry.

### Fixed

- Fixed a NullPointerException when an order has no shipping address.
- Fixed "HTTP 503 Service Unavailable" responses during rolling restarts.

## OrderHub 5.1.3

This patch release depends on Jackson 2.16 and fixes CVE-2023-35116. Build the service with mvn clean package and run it with java -jar orderhub.jar.

### Configuration

Set ORDERHUB_DB_URL to the JDBC URL of the database. In application.yml, set server.port to 9090.
