import { AsyncPipe, JsonPipe } from '@angular/common';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { finalize, Observable } from 'rxjs';
import { ApiService } from '../../core/api/api.service';
import { MediaRead } from '../../core/api/models';

@Component({
  imports: [AsyncPipe, JsonPipe, ReactiveFormsModule],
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
              <div class="actions">
                <button type="button" (click)="edit(post)">Edit</button>
                <button type="button" [disabled]="busy()" (click)="remove(post.id)">Delete</button>
              </div>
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
        <label>
          Stylist
          <select formControlName="stylistId" [disabled]="selected() !== null">
            <option [ngValue]="null">Salon-wide post</option>
            @if (users$ | async; as users) {
              @for (user of users; track user.id) {
                @if (user.role === 'stylist') {
                  <option [ngValue]="user.id">{{ user.displayName }}</option>
                }
              }
            }
          </select>
        </label>
        <div class="actions">
          <button type="submit" [disabled]="form.invalid || busy()">{{ selected() ? 'Save media' : 'Create media' }}</button>
          @if (selected()) { <button type="button" (click)="clearEdit()">Cancel edit</button> }
        </div>
      </form>
      @if (busy()) { <p>Saving media…</p> }
      @if (result(); as response) { <pre>{{ response | json }}</pre> }
    </section>
  `,
})
export class MediaAdminComponent {
  private readonly destroyRef = inject(DestroyRef);
  private readonly api = inject(ApiService);
  protected media$: Observable<MediaRead[]> = this.api.getMedia();
  protected readonly users$ = this.api.getUsers();
  protected readonly busy = signal(false);
  protected readonly result = signal<unknown>(null);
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
          stylistId: value.stylistId,
        });
    this.run(request, () => {
      this.clearEdit();
      this.media$ = this.api.getMedia();
    });
  }

  protected remove(mediaId: number): void {
    this.run(this.api.deleteMedia(mediaId), () => {
      this.media$ = this.api.getMedia();
    });
  }

  private run<T>(request: Observable<T>, onSuccess: (response: T) => void): void {
    this.busy.set(true);
    request
      .pipe(takeUntilDestroyed(this.destroyRef), finalize(() => this.busy.set(false)))
      .subscribe((response) => {
        this.result.set(response ?? 'Request completed.');
        onSuccess(response);
      });
  }
}
