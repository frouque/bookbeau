import { Injectable, signal } from '@angular/core';

export interface LastExchange {
  method: string;
  url: string;
  status: number;
  correlationId: string | null;
  body: unknown;
}

@Injectable({ providedIn: 'root' })
export class DebugService {
  readonly lastExchange = signal<LastExchange | null>(null);
  readonly tamperNextToken = signal(false);

  tamperTokenOnNextRequest(): void {
    this.tamperNextToken.set(true);
  }

  consumeTamperFlag(): boolean {
    const enabled = this.tamperNextToken();
    this.tamperNextToken.set(false);
    return enabled;
  }

  record(exchange: LastExchange): void {
    this.lastExchange.set(exchange);
  }
}
