package demo.auth

import org.springframework.web.bind.annotation.*

object AuthSettings {
    const val TOKEN_MINUTES = 30
}

@RestController
@RequestMapping("/api/v1/auth")
class AuthController(private val attempts: LoginAttemptService) {
    @PostMapping("/login") fun login(@RequestBody body: LoginRequest): TokenResponse = TODO()
}
