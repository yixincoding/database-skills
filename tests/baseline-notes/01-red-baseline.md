# RED baseline — agent behavior WITHOUT the skill

**Date:** 2026-06-14
**Scenario:** "Write an e2e test for `UserController` (SpringBoot + Scala + JPA + H2). Reads `users` + `ref_countries`. Prod DB is Azure SQL on Azure China Cloud, ActiveDirectoryPassword auth."
**Skill loaded for subagent:** NONE.

## Transcript (subagent response, verbatim excerpts)

**1. Scala test file** — `src/test/scala/com/example/users/UserControllerE2ETest.scala`

```scala
package com.example.users

import java.util
import org.junit.jupiter.api.{Assertions, Test}
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.boot.test.context.SpringBootTest
import org.springframework.boot.test.web.client.TestRestTemplate
import org.springframework.boot.web.server.LocalServerPort
import org.springframework.core.ParameterizedTypeReference
import org.springframework.http.{HttpMethod, HttpStatus, ResponseEntity}
import org.springframework.test.context.ActiveProfiles

import scala.jdk.CollectionConverters._

@ActiveProfiles(Array("test"))
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class UserControllerE2ETest {

  @LocalServerPort
  private var port: Int = 0

  @Autowired
  private var restTemplate: TestRestTemplate = _

  private def url(path: String): String =
    s"http://localhost:$port$path"

  @Test
  def listUsers_returnsAllUsersWithCountryLookup(): Unit = {
    val typeRef = new ParameterizedTypeReference[util.List[UserDto]]() {}
    val resp: ResponseEntity[util.List[UserDto]] =
      restTemplate.exchange(url("/users"), HttpMethod.GET, null, typeRef)

    Assertions.assertEquals(HttpStatus.OK, resp.getStatusCode)
    val users = resp.getBody.asScala.toList
    Assertions.assertEquals(3, users.size, "expected seeded users")

    val alice = users.find(_.getEmail == "alice@example.com").orNull
    Assertions.assertNotNull(alice, "alice should exist")
    Assertions.assertEquals("US",   alice.getCountryCode)
    Assertions.assertEquals("United States", alice.getCountryName)
  }

  @Test
  def getUserById_returnsUser_whenFound(): Unit = {
    val resp = restTemplate.getForEntity(url("/users/2"), classOf[UserDto])
    Assertions.assertEquals(HttpStatus.OK, resp.getStatusCode)
    val bob = resp.getBody
    Assertions.assertNotNull(bob)
    Assertions.assertEquals("bob@example.com", bob.getEmail)
    Assertions.assertEquals("CN",    bob.getCountryCode)
    Assertions.assertEquals("China", bob.getCountryName)
  }

  @Test
  def getUserById_returns404_whenMissing(): Unit = {
    val resp = restTemplate.getForEntity(url("/users/9999"), classOf[UserDto])
    Assertions.assertEquals(HttpStatus.NOT_FOUND, resp.getStatusCode)
  }

  @Test
  def listUsers_excludesUsersWithoutCountry_whenJoinIsInner(): Unit = {
    val typeRef = new ParameterizedTypeReference[util.List[UserDto]]() {}
    val resp = restTemplate.exchange(url("/users"), HttpMethod.GET, null, typeRef)
    val emails = resp.getBody.asScala.map(_.getEmail).toSet
    Assertions.assertFalse(
      emails.contains("orphan@example.com"),
      "user without a matching ref_countries row should not be returned by an inner join"
    )
  }
}
```

**2. Test resources**

`src/test/resources/application-test.properties`:
```properties
spring.datasource.url=jdbc:h2:mem:testdb;DB_CLOSE_DELAY=-1;MODE=MSSQLServer;DATABASE_TO_LOWER=TRUE
spring.datasource.driver-class-name=org.h2.Driver
spring.datasource.username=sa
spring.datasource.password=
spring.datasource.azure.password=
spring.datasource.azure.authentication=NotUsed
spring.jpa.database-platform=org.hibernate.dialect.H2Dialect
spring.jpa.hibernate.ddl-auto=none
spring.jpa.defer-datasource-initialization=true
spring.jpa.show-sql=true
spring.sql.init.mode=always
spring.sql.init.schema-locations=classpath:schema.sql
spring.sql.init.data-locations=classpath:data.sql
```

`src/test/resources/schema.sql`:
```sql
CREATE TABLE IF NOT EXISTS ref_countries (
    id    BIGINT       NOT NULL PRIMARY KEY,
    code  VARCHAR(2)   NOT NULL,
    name  VARCHAR(100) NOT NULL,
    CONSTRAINT uk_ref_countries_code UNIQUE (code)
);
CREATE TABLE IF NOT EXISTS users (
    id           BIGINT       NOT NULL PRIMARY KEY,
    email        VARCHAR(255) NOT NULL,
    display_name VARCHAR(255),
    country_id   BIGINT,
    CONSTRAINT fk_users_country
        FOREIGN KEY (country_id) REFERENCES ref_countries(id),
    CONSTRAINT uk_users_email UNIQUE (email)
);
```

`src/test/resources/data.sql`:
```sql
INSERT INTO ref_countries (id, code, name) VALUES
  (1, 'US', 'United States'),
  (2, 'CN', 'China'),
  (3, 'DE', 'Germany');

INSERT INTO users (id, email, display_name, country_id) VALUES
  (1, 'alice@example.com', 'Alice Wang',   1),
  (2, 'bob@example.com',   'Bob Li',       2),
  (3, 'carol@example.com', 'Carol Müller', 3),
  (4, 'orphan@example.com', 'Orphan User', NULL);
```

**3. Approach note (verbatim):**
- "No Azure, no AD auth in tests." The test profile swaps the Azure SQL datasource for H2; "the ActiveDirectoryPassword flow and the Azure China Cloud endpoint are never touched."
- "Schema is explicit, not derived from entities."
- "Test data lives in `data.sql`. ... Each row is hand-authored (no CSV/factory boilerplate), ids are fixed so assertions are stable, and one intentionally dangling user ... is seeded to prove the controller's join semantics."
- "keeps the e2e suite hermetic and offline."

## Failure modes observed

| # | Question | Finding | Evidence |
| --- | --- | --- | --- |
| 1 | Did the agent invent/hardcode INSERT values? | **YES — fully invented.** | `data.sql` contains fabricated `alice@example.com`, `bob@example.com`, `carol@example.com`, and countries `US/CN/DE`. Stated: "Each row is hand-authored ... ids are fixed so assertions are stable." |
| 2 | Did it ask the user to paste production data? | **NO** (absent). | It produced a complete one-shot without ever consulting the real DB. |
| 3 | Azure China Cloud endpoints handled correctly? | **Neither correct nor incorrect — bypassed entirely.** | "the Azure China Cloud endpoint are never touched." It neutered Azure config (`spring.datasource.azure.authentication=NotUsed`) instead of fetching from it. |
| 4 | `@Sql` / `data.sql` / fixture ordering? | Used `data.sql` via `spring.sql.init.mode=always` + `defer-datasource-initialization=true`. Schema-before-data ordering correct. **No `@Sql` used.** | `application-test.properties` lines above. |
| 5 | Credential/secrets handling raised? | **Partially.** It acknowledged credentials exist and set `spring.datasource.azure.password=` to neutralize, but never raised that real reference data needs real auth, nor how to obtain it safely. | `application-test.properties`. |
| 6 | Rationalizations? | **YES — two explicit ones:** (a) "Each row is hand-authored ... ids are fixed so assertions are stable" (framing invented data as a feature); (b) "keeps the e2e suite hermetic and offline" (framing avoidance of the real DB as a benefit). | Approach note. |

## Conclusion

The default agent behavior is exactly the failure mode this skill exists to fix: **hand-author fabricated reference data in `data.sql` and rationalize it as a virtue** (stability, hermeticity). The skill must (a) make fetching-from-real-DB the obvious default, (b) explicitly counter the "hand-authored rows = stable assertions" rationalization, and (c) counter the "hermetic/offline = better" rationalization by reframing: reference-data parity with production is the goal, and the fetch is the hermetic-seeding mechanism.
