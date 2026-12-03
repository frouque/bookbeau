import { Pipe, PipeTransform } from '@angular/core';

@Pipe({ name: 'salonDate', standalone: true, pure: true })
export class SalonDatePipe implements PipeTransform {
  transform(value: string, timezone?: string | null): string {
    if (!timezone || Number.isNaN(new Date(value).getTime())) {
      return value;
    }
    try {
      return new Intl.DateTimeFormat(undefined, {
        dateStyle: 'medium',
        timeStyle: 'short',
        timeZone: timezone,
      }).format(new Date(value));
    } catch {
      return value;
    }
  }
}
