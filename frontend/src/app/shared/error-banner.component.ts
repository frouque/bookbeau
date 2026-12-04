import { Component, computed, inject } from '@angular/core';
import { ApiErrorService } from '../core/http/api-error.service';
import { ErrorResponse } from '../core/api/models';

/** Shows the last failed API call as the backend answered it. */
@Component({
  selector: 'app-error-banner',
  template: `
    @if (errors.error(); as error) {
      <div class="error-banner" role="alert">
        <div>
          <strong>{{ error.status ? 'Error ' + error.status : 'No connection' }}</strong>
          <p>{{ body()?.message || 'The server could not be reached.' }}</p>
          @if (body()?.correlationId; as id) { <small>Correlation ID: {{ id }}</small> }
        </div>
        <button type="button" aria-label="Dismiss error" (click)="errors.dismiss()">×</button>
      </div>
    }
  `,
})
export class ErrorBannerComponent {
  protected readonly errors = inject(ApiErrorService);
  protected readonly body = computed(() => this.errors.error()?.error as ErrorResponse | null);

  constructor() {
    // Don't show an error left over from another page.
    this.errors.dismiss();
  }
}
