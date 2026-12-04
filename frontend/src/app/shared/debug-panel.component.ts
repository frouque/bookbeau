import { JsonPipe } from '@angular/common';
import { Component, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { AuthService } from '../core/auth/auth.service';
import { DebugService } from '../core/debug/debug.service';

@Component({
  imports: [JsonPipe, RouterLink],
  selector: 'app-debug-panel',
  template: `
    <section class="debug-bar" [class.debug-expanded]="expanded()">
      <div class="debug-actions">
        <button type="button" (click)="expanded.update((value) => !value)">
          {{ expanded() ? 'Hide' : 'Show' }} API debug panel
        </button>
        <a routerLink="/race">Run race test</a>
      </div>
      @if (expanded()) {
        <h2>Last API exchange</h2>
        @if (debug.lastExchange(); as exchange) {
          <p>{{ exchange.method }} {{ exchange.url }}</p>
          <p>HTTP status: {{ exchange.status }}</p>
          <p>Correlation ID: {{ exchange.correlationId || 'Not provided' }}</p>
          <pre>{{ exchange.body | json }}</pre>
        } @else {
          <p>No API request has been made.</p>
        }
        <div class="actions">
          <button type="button" (click)="debug.tamperTokenOnNextRequest()">Tamper token</button>
          <button type="button" (click)="auth.clearToken()">Clear token</button>
        </div>
        @if (debug.tamperNextToken()) {
          <p>Token tampering is armed for the next request.</p>
        }
      }
    </section>
  `,
})
export class DebugPanelComponent {
  protected readonly auth = inject(AuthService);
  protected readonly debug = inject(DebugService);
  protected readonly expanded = signal(false);
}
