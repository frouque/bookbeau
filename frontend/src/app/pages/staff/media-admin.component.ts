import { AsyncPipe } from '@angular/common';
import { Component, DestroyRef, inject, input, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { finalize, Observable } from 'rxjs';
import { ApiService } from '../../core/api/api.service';
import { MediaRead, UserPublic } from '../../core/api/models';
import { AuthService } from '../../core/auth/auth.service';

@Component({
  imports: [AsyncPipe, ReactiveFormsModule],
  selector: 'app-media-admin',
  template: `
    <section>
      <h2>Media</h2>
      @if (media$ | async; as media) {
        @for (post of media; track post.id) {
          <article class="panel">
            <img [src]="post.url" [alt]="post.caption || 'Salon media'" width="160">
            <div class="admin-record-content">
              <p>{{ post.caption }}</p>
              @if (auth.canManage(post.stylistId)) {
                <div class="actions">
                  <button type="button" (click)="edit(post)">Edit</button>
                  <button type="button" [disabled]="busy()" (click)="remove(post.id)">Delete</button>
                </div>
              }
            </div>
          </article>
        } @empty {
          <p>No media posts were returned.</p>
        }
      } @else {
        <p>Loading media…</p>
      }
      <form [formGroup]="form" (ngSubmit)="save()" class="panel">
        <h3>{{ selected() ? 'Edit media post' : 'Create media post' }}</h3>
        <label>Image URL <input formControlName="url" type="url" required maxlength="2048"></label>
        <label>Caption <textarea formControlName="caption" maxlength="2000"></textarea></label>
        @if (auth.isOwner() && !selected()) {
          <label>
            Stylist
            <select formControlName="stylistId">
              <option [ngValue]="null">Salon-wide post</option>
              @for (user of staff(); track user.id) {
                @if (user.role === 'stylist') {
                  <option [ngValue]="user.id">{{ user.displayName }}</option>
                }
              }
            </select>
          </label>
        }
        <div class="actions">
          <button type="submit" [disabled]="form.invalid || busy()">{{ selected() ? 'Save media' : 'Create media' }}</button>
          @if (selected()) { <button type="button" (click)="clearEdit()">Cancel edit</button> }
        </div>
      </form>
      @if (busy()) { <p>Saving media…</p> }
      @if (message(); as text) { <p role="status">{{ text }}</p> }
    </section>
  `,
})
export class MediaAdminComponent {
  private readonly destroyRef = inject(DestroyRef);
  private readonly api = inject(ApiService);
  protected readonly auth = inject(AuthService);
  readonly staff = input.required<UserPublic[]>();
  protected media$: Observable<MediaRead[]> = this.api.getMedia();
  protected readonly busy = signal(false);
  protected readonly message = signal<string | null>(null);
  protected readonly selected = signal<MediaRead | null>(null);
  protected readonly form = new FormGroup({
    url: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.maxLength(2048)] }),
    caption: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(2000)] }),
    stylistId: new FormControl<number | null>(null),
  });

  protected edit(post: MediaRead): void {
    this.selected.set(post);
    this.form.patchValue({ url: post.url, caption: post.caption || '', stylistId: post.stylistId ?? null });
  }

  protected clearEdit(): void {
    this.selected.set(null);
    this.form.reset({ url: '', caption: '', stylistId: null });
  }

  protected save(): void {
    if (this.form.invalid) {
      return;
    }
    const value = this.form.getRawValue();
    const selected = this.selected();
    const request = selected
      ? this.api.updateMedia(selected.id, { url: value.url, caption: value.caption || null })
      : this.api.createMedia({
          url: value.url,
          caption: value.caption || null,
          // A stylist can only post for themselves.
          stylistId: this.auth.isOwner() ? value.stylistId : this.auth.user()?.id,
        });
    this.run(request, selected ? 'Media saved.' : 'Media created.', () => {
      this.clearEdit();
      this.media$ = this.api.getMedia();
    });
  }

  protected remove(mediaId: number): void {
    this.run(this.api.deleteMedia(mediaId), 'Media deleted.', () => {
      this.media$ = this.api.getMedia();
    });
  }

  private run(request: Observable<unknown>, message: string, onSuccess?: () => void): void {
    this.busy.set(true);
    this.message.set(null);
    request
      .pipe(takeUntilDestroyed(this.destroyRef), finalize(() => this.busy.set(false)))
      .subscribe(() => {
        this.message.set(message);
        onSuccess?.();
      });
  }
}
