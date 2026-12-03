import { HttpErrorResponse } from '@angular/common/http';
import { Injectable, signal } from '@angular/core';

@Injectable({ providedIn: 'root' })
export class ApiErrorService {
  readonly error = signal<HttpErrorResponse | null>(null);

  show(error: HttpErrorResponse): void {
    this.error.set(error);
  }

  dismiss(): void {
    this.error.set(null);
  }
}
