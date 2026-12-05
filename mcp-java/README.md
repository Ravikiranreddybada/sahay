# Java reminder MCP server

Java 21/Spring Boot implementation of the reminder write contract. `POST /tools/reminders` requires a bearer credential, session-derived `X-User-Id`, and `Idempotency-Key`; repeated keys return the original scheduled reminder. Build with `mvn package` after JDK 21 and Maven are installed.
