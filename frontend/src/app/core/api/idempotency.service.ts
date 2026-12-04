import { Injectable } from '@angular/core';

@Injectable({ providedIn: 'root' })
export class IdempotencyService {
  createKey(): string {
    return crypto.randomUUID();
  }
}
