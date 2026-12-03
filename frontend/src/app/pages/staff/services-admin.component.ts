import { AsyncPipe, JsonPipe } from '@angular/common';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormControl, FormGroup, FormsModule, ReactiveFormsModule, Validators } from '@angular/forms';
import { finalize, Observable } from 'rxjs';
import { ApiService } from '../../core/api/api.service';
import { ServiceRead } from '../../core/api/models';

@Component({
  imports: [AsyncPipe, JsonPipe, FormsModule, ReactiveFormsModule],
  selector: 'app-services-admin',
  template: `
    <section>
      <h2>Services</h2>
      @if (services$ | async; as services) {
        @for (service of services; track service.id) {
          <article class="panel">
            <div class="admin-record-content">
              <strong>{{ service.name }}</strong> · {{ service.durationMinutes }} min · {{ service.price }}
              <div class="actions">
                <button type="button" (click)="edit(service)">Edit</button>
                <button type="button" [disabled]="busy()" (click)="remove(service.id)">Delete</button>
              </div>
            </div>
          </article>
        } @empty {
          <p>No services were returned.</p>
        }
      } @else {
        <p>Loading services…</p>
      }
      <form [formGroup]="form" (ngSubmit)="save()" class="panel">
        <h3>{{ selected() ? 'Edit service' : 'Add service' }}</h3>
        <label>Name <input formControlName="name" required maxlength="100"></label>
        <label>Description <textarea formControlName="description" maxlength="1000"></textarea></label>
        <label>Duration in minutes <input type="number" formControlName="durationMinutes" required min="1" max="1440"></label>
        <label>Price <input type="number" formControlName="price" required min="0" step="0.01"></label>
        <div class="actions">
          <button type="submit" [disabled]="form.invalid || busy()">{{ selected() ? 'Save service' : 'Create service' }}</button>
          @if (selected()) { <button type="button" (click)="clearEdit()">Cancel edit</button> }
        </div>
      </form>

      <div class="assignment-panel">
        <h3>Stylist service list</h3>
        <label>
          Stylist
          <select [(ngModel)]="stylistId" (ngModelChange)="loadAssignments($event)">
            <option [ngValue]="null">Choose a stylist</option>
            @if (users$ | async; as users) {
              @for (user of users; track user.id) {
                @if (user.role === 'stylist') {
                  <option [ngValue]="user.id">{{ user.displayName }}</option>
                }
              }
            }
          </select>
        </label>
        @if (services$ | async; as services) {
          <div class="assignment-options">
            @for (service of services; track service.id) {
              <label class="assignment-option"><input type="checkbox" [checked]="assignmentIds().includes(service.id)" (change)="toggle(service.id, $event)"> {{ service.name }}</label>
            }
          </div>
        }
        <button type="button" [disabled]="stylistId === null || busy()" (click)="saveAssignments()">Save stylist service list</button>
      </div>
      @if (busy()) { <p>Saving services…</p> }
      @if (result(); as response) { <pre>{{ response | json }}</pre> }
    </section>
  `,
})
export class ServicesAdminComponent {
  private readonly destroyRef = inject(DestroyRef);
  private readonly api = inject(ApiService);
  protected services$: Observable<ServiceRead[]> = this.api.getServices();
  protected readonly users$ = this.api.getUsers();
  protected readonly busy = signal(false);
  protected readonly result = signal<unknown>(null);
  protected readonly selected = signal<ServiceRead | null>(null);
  protected readonly assignmentIds = signal<number[]>([]);
  protected stylistId: number | null = null;
  protected readonly form = new FormGroup({
    name: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.maxLength(100)] }),
    description: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(1000)] }),
    durationMinutes: new FormControl(0, { nonNullable: true, validators: [Validators.required, Validators.min(1), Validators.max(1440)] }),
    price: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.min(0)] }),
  });

  protected edit(service: ServiceRead): void {
    this.selected.set(service);
    this.form.setValue({
      name: service.name,
      description: service.description || '',
      durationMinutes: service.durationMinutes,
      price: service.price,
    });
  }

  protected clearEdit(): void {
    this.selected.set(null);
    this.form.reset({ name: '', description: '', durationMinutes: 0, price: '' });
  }

  protected save(): void {
    if (this.form.invalid) {
      return;
    }
    const value = this.form.getRawValue();
    const body = {
      name: value.name,
      description: value.description || null,
      durationMinutes: value.durationMinutes,
      price: value.price,
    };
    const selected = this.selected();
    const request = selected
      ? this.api.updateService(selected.id, body)
      : this.api.createService(body);
    this.run(request, () => {
      this.clearEdit();
      this.services$ = this.api.getServices();
    });
  }

  protected remove(serviceId: number): void {
    this.run(this.api.deleteService(serviceId), () => {
      this.services$ = this.api.getServices();
    });
  }

  protected loadAssignments(stylistId: number | null): void {
    this.assignmentIds.set([]);
    if (stylistId === null) {
      return;
    }
    this.run(this.api.getStylistServices(stylistId), (services) => {
      this.assignmentIds.set(services.map((service) => service.id));
    });
  }

  protected toggle(serviceId: number, event: Event): void {
    const checked = (event.target as HTMLInputElement).checked;
    this.assignmentIds.update((ids) =>
      checked ? [...ids, serviceId] : ids.filter((id) => id !== serviceId),
    );
  }

  protected saveAssignments(): void {
    if (this.stylistId === null) {
      return;
    }
    this.run(
      this.api.setStylistServices(this.stylistId, this.assignmentIds()),
      () => undefined,
    );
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
