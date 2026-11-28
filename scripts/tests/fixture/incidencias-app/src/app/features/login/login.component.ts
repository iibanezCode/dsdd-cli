import { Component, inject } from '@angular/core';
import { AuthService } from '../../core/auth.service';

@Component({ selector: 'app-login', template: '' })
export class LoginComponent {
  private auth = inject(AuthService);
  email = '';
  password = '';
  submit() {
    this.auth.login(this.email, this.password);
  }
}
