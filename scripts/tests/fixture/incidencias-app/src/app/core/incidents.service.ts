import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { environment } from '../../environments/environment';

@Injectable({ providedIn: 'root' })
export class IncidentsService {
  private http = inject(HttpClient);

  list() {
    return this.http.get<unknown[]>(`${environment.api}/incidents`);
  }

  attach(id: number, file: Blob) {
    return this.http.post<void>(
      `${environment.api}/incidents/${id}/attachments`, file);
  }

  legacy() {
    return this.http.delete<void>(`${environment.api}/legacy/cleanup`);
  }
}
