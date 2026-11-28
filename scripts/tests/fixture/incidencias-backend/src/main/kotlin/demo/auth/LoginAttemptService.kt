package demo.auth

import org.springframework.scheduling.annotation.Scheduled
import org.springframework.stereotype.Service

@Service
class LoginAttemptService {
    fun registerFailure(email: String): Boolean = TODO()

    @Scheduled(cron = "0 0 * * * *")
    fun unlockExpired() = TODO()
}
