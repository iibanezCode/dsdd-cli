package demo.incidents

import jakarta.persistence.Entity
import org.springframework.web.bind.annotation.*

@Entity
class Incident(val id: Long, val closed: Boolean)

@RestController
@RequestMapping("/api/v1/incidents")
class AttachmentController(private val notifier: IncidentNotifier) {
    @GetMapping fun list(): List<Incident> = TODO()

    @PostMapping("/{id}/attachments") fun attach(@PathVariable id: Long) = TODO()

    @GetMapping("/actuator-like/ping") fun ping() = "pong"
}
