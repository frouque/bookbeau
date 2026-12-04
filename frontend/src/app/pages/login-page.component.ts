import { DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { finalize } from 'rxjs';
import { Router } from '@angular/router';
import { AuthService } from '../core/auth/auth.service';
import { ErrorBannerComponent } from '../shared/error-banner.component';
import { WorkingHoursEditorComponent } from '../shared/working-hours-editor.component';

@Component({
  imports: [DatePipe, ReactiveFormsModule, ErrorBannerComponent, WorkingHoursEditorComponent],
  template: `
    <div class="interior-page form-page auth-page">
      @if (auth.isLoggedIn()) {
        @if (auth.user(); as user) {
          <app-error-banner />
          <header class="interior-hero compact-hero account-hero">
            <div><p class="eyebrow">Your account</p><h1>Personal details</h1></div>
            <button type="button" class="account-signout" (click)="auth.logout()">Sign out</button>
          </header>
          <section class="account-overview">
            <article class="account-card">
              <p class="eyebrow dark">Personal details</p>
              <dl>
                <div><dt>Name</dt><dd>{{ user.displayName }}</dd></div>
                <div><dt>Email</dt><dd>{{ user.email }}</dd></div>
                <div><dt>Role</dt><dd>{{ user.role }}</dd></div>
              </dl>
            </article>
            <article class="account-card">
              <p class="eyebrow dark">Account settings</p>
              <dl>
                <div><dt>Salon account</dt><dd>#{{ user.salonId }}</dd></div>
                <div><dt>Member since</dt><dd>{{ user.createdAt | date: 'longDate' }}</dd></div>
              </dl>
            </article>
            <app-working-hours-editor />
          </section>
        }
      } @else {
        <header class="interior-hero compact-hero">
          <div><p class="eyebrow">Staff access</p><h1>Account</h1></div>
        </header>
        <section class="application-form-section">
          <form [formGroup]="loginForm" (ngSubmit)="login()" class="panel login-panel">
            <label>Email <input formControlName="email" type="email" required></label>
            <label>Password <input formControlName="password" type="password" required></label>
            <p class="login-reminder">Do not have login credentials? Ask your salon owner for your account details.</p>
            @if (signInError(); as message) {
              <p class="login-error" role="alert">{{ message }}</p>
            }
            <button type="submit" [disabled]="loginForm.invalid || busy()">Log in</button>
            @if (busy()) { <p>Signing in…</p> }
          </form>
        </section>
      }
    </div>
  `,
})
export class LoginPageComponent {
  private readonly destroyRef = inject(DestroyRef);
  private readonly router = inject(Router);
  protected readonly auth = inject(AuthService);
  protected readonly busy = signal(false);
  protected readonly signInError = signal<string | null>(null);
  protected readonly loginForm = new FormGroup({
    email: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.email] }),
    password: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
  });

  protected login(): void {
    if (this.loginForm.invalid) {
      return;
    }
    this.signInError.set(null);
    this.busy.set(true);
    this.auth
      .login(this.loginForm.getRawValue())
      .pipe(takeUntilDestroyed(this.destroyRef), finalize(() => this.busy.set(false)))
      .subscribe(() => {
        void this.router.navigateByUrl('/staff');
      }, (error: unknown) => this.signInError.set(this.getSignInError(error)));
  }

  private getSignInError(error: unknown): string {
    if (!(error instanceof HttpErrorResponse)) {
      return 'Sign in failed. Please try again.';
    }

    if (error.status === 401) {
      return 'Email or password is incorrect. Please try again.';
    }

    const body: unknown = error.error;
    if (body && typeof body === 'object') {
      if ('message' in body && typeof body.message === 'string') {
        return body.message;
      }
      if ('detail' in body && typeof body.detail === 'string') {
        return body.detail;
      }
    }

    return error.status === 0
      ? 'Unable to reach the server. Please try again.'
      : 'Sign in failed. Please try again.';
  }
}
