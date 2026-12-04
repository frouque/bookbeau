import {
  HttpErrorResponse,
  HttpEvent,
  HttpInterceptorFn,
  HttpResponse,
} from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, tap, throwError } from 'rxjs';
import { AuthService } from '../auth/auth.service';
import { DebugService } from '../debug/debug.service';
import { ApiErrorService } from './api-error.service';

export const apiInterceptor: HttpInterceptorFn = (request, next) => {
  const auth = inject(AuthService);
  const debug = inject(DebugService);
  const errors = inject(ApiErrorService);
  const shouldTamper = debug.consumeTamperFlag();
  const token = auth.getToken();
  let outgoing = request;

  if (token) {
    const outgoingToken = shouldTamper ? tamperSignature(token) : token;
    outgoing = request.clone({
      setHeaders: { Authorization: `Bearer ${outgoingToken}` },
    });
  }

  return next(outgoing).pipe(
    tap((event: HttpEvent<unknown>) => {
      if (event instanceof HttpResponse) {
        if (request.method !== 'GET') {
          errors.dismiss();
        }
        debug.record({
          method: request.method,
          url: request.urlWithParams,
          status: event.status,
          correlationId:
            event.headers.get('X-Correlation-ID') ?? event.headers.get('X-Request-ID'),
          body: event.body,
        });
      }
    }),
    catchError((error: unknown) => {
      if (error instanceof HttpErrorResponse) {
        const body = error.error as { correlationId?: string } | null;
        const correlationId =
          error.headers.get('X-Correlation-ID') ??
          error.headers.get('X-Request-ID') ??
          body?.correlationId ??
          null;
        debug.record({
          method: request.method,
          url: request.urlWithParams,
          status: error.status,
          correlationId,
          body: error.error,
        });
        errors.show(error);
      }
      return throwError(() => error);
    }),
  );
};

function tamperSignature(token: string): string {
  const segments = token.split('.');
  const signatureIndex = segments.length - 1;
  const signature = segments[signatureIndex];
  if (!signature) {
    return `${token}x`;
  }
  segments[signatureIndex] = `${signature[0] === 'a' ? 'b' : 'a'}${signature.slice(1)}`;
  return segments.join('.');
}
