import { StylistSchedule } from '../core/api/stylist-availability.service';

export interface AvailableAppointment {
  key: string;
  stylistId: number;
  stylistName: string;
  serviceId: number;
  serviceName: string;
  price: string;
  startTime: string;
  endTime: string;
  dateTimeLabel: string;
}

const BOOKING_WINDOW_DAYS = 30;
const START_INTERVAL_MINUTES = 15;

export function getAvailableAppointments(
  schedules: StylistSchedule[],
  timeZone: string,
  stylistId = 0,
  serviceId = 0,
  now = new Date(),
): AvailableAppointment[] {
  const partsFormatter = createPartsFormatter(timeZone);
  const labelFormatter = new Intl.DateTimeFormat('en-US', {
    timeZone,
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
  const today = getDateParts(now, partsFormatter);
  const slots: AvailableAppointment[] = [];

  for (let dayOffset = 0; dayOffset < BOOKING_WINDOW_DAYS; dayOffset += 1) {
    const date = new Date(Date.UTC(today.year, today.month - 1, today.day + dayOffset));
    const dateKey = `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())}`;
    const weekday = (date.getUTCDay() + 6) % 7;

    for (const schedule of schedules) {
      if (stylistId !== 0 && schedule.stylist.id !== stylistId) {
        continue;
      }

      for (const hours of schedule.workingHours) {
        if (hours.weekday !== weekday) {
          continue;
        }
        const openingMinute = clockMinutes(hours.startTime);
        const closingMinute = clockMinutes(hours.endTime);

        for (const service of schedule.services) {
          if (serviceId !== 0 && service.id !== serviceId) {
            continue;
          }

          for (
            let startMinute = openingMinute;
            startMinute + service.durationMinutes <= closingMinute;
            startMinute += START_INTERVAL_MINUTES
          ) {
            const start = localDateTimeToUtc(dateKey, startMinute, partsFormatter);
            if (!start || start.getTime() <= now.getTime()) {
              continue;
            }

            const end = new Date(start.getTime() + service.durationMinutes * 60_000);
            const localEnd = getDateParts(end, partsFormatter);
            if (
              dateKeyFor(localEnd) !== dateKey ||
              localEnd.hour * 60 + localEnd.minute > closingMinute ||
              overlapsBusySlot(start, end, schedule.busySlots)
            ) {
              continue;
            }

            slots.push({
              key: `${schedule.stylist.id}:${service.id}:${start.toISOString()}`,
              stylistId: schedule.stylist.id,
              stylistName: schedule.stylist.displayName,
              serviceId: service.id,
              serviceName: service.name,
              price: service.price,
              startTime: start.toISOString(),
              endTime: end.toISOString(),
              dateTimeLabel: labelFormatter.format(start),
            });
          }
        }
      }
    }
  }

  return slots.sort((left, right) => left.startTime.localeCompare(right.startTime));
}

export function getServiceAppointments(
  appointments: AvailableAppointment[],
  serviceId: number,
  limit = 6,
): AvailableAppointment[] {
  return appointments.filter((appointment) => appointment.serviceId === serviceId).slice(0, limit);
}

function overlapsBusySlot(
  start: Date,
  end: Date,
  busySlots: StylistSchedule['busySlots'],
): boolean {
  return busySlots.some((slot) => {
    const busyStart = Date.parse(slot.startTime);
    const busyEnd = Date.parse(slot.endTime);
    return start.getTime() < busyEnd && end.getTime() > busyStart;
  });
}

export function createPartsFormatter(timeZone: string): Intl.DateTimeFormat {
  return new Intl.DateTimeFormat('en-US', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
  });
}

export function localDateTimeToUtc(
  dateKey: string,
  minuteOfDay: number,
  formatter: Intl.DateTimeFormat,
): Date | null {
  const [year, month, day] = dateKey.split('-').map(Number);
  const hour = Math.floor(minuteOfDay / 60);
  const minute = minuteOfDay % 60;
  const desiredAsUtc = Date.UTC(year, month - 1, day, hour, minute);
  let timestamp = desiredAsUtc;

  for (let attempt = 0; attempt < 4; attempt += 1) {
    const actual = getDateParts(new Date(timestamp), formatter);
    const actualAsUtc = Date.UTC(
      actual.year,
      actual.month - 1,
      actual.day,
      actual.hour,
      actual.minute,
      actual.second,
    );
    const correction = desiredAsUtc - actualAsUtc;
    if (correction === 0) {
      break;
    }
    timestamp += correction;
  }

  const resolved = new Date(timestamp);
  const actual = getDateParts(resolved, formatter);
  return dateKeyFor(actual) === dateKey &&
    actual.hour === hour &&
    actual.minute === minute
    ? resolved
    : null;
}

export function getDateParts(date: Date, formatter: Intl.DateTimeFormat): {
  year: number;
  month: number;
  day: number;
  hour: number;
  minute: number;
  second: number;
} {
  const parts = formatter.formatToParts(date);
  const value = (type: Intl.DateTimeFormatPartTypes): number =>
    Number(parts.find((part) => part.type === type)?.value);
  return {
    year: value('year'),
    month: value('month'),
    day: value('day'),
    hour: value('hour'),
    minute: value('minute'),
    second: value('second'),
  };
}

export function dateKeyFor(parts: { year: number; month: number; day: number }): string {
  return `${parts.year}-${pad(parts.month)}-${pad(parts.day)}`;
}

export function clockMinutes(value: string): number {
  const [hour, minute] = value.split(':').map(Number);
  return hour * 60 + minute;
}

export function pad(value: number): string {
  return String(value).padStart(2, '0');
}
