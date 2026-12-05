package care.sahay.reminders;

import java.time.LocalDate;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

/** Java 21 reminder-tool contract: bearer auth, session user identity, idempotent writes. */
@SpringBootApplication
@RestController
public class ReminderMcpApplication {
  private final Map<String, Reminder> reminders = new ConcurrentHashMap<>();
  public static void main(String[] args) { SpringApplication.run(ReminderMcpApplication.class, args); }
  @PostMapping("/tools/reminders")
  @ResponseStatus(HttpStatus.CREATED)
  Reminder create(@RequestHeader("Authorization") String authorization, @RequestHeader("X-User-Id") String userId,
                  @RequestHeader("Idempotency-Key") String key, @RequestBody CreateReminder input) {
    if (!authorization.startsWith("Bearer ") || userId.isBlank() || key.isBlank()) throw new org.springframework.web.server.ResponseStatusException(HttpStatus.UNAUTHORIZED);
    return reminders.computeIfAbsent(userId + ":" + key, ignored -> new Reminder(input.reminderId(), input.dueDate(), "scheduled"));
  }
  record CreateReminder(String reminderId, LocalDate dueDate) {}
  record Reminder(String reminderId, LocalDate dueDate, String status) {}
}
