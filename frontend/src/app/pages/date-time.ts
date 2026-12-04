import {
  clockMinutes,
  createPartsFormatter,
  dateKeyFor,
  getDateParts,
  localDateTimeToUtc,
  pad,
} from './availability';

/** A datetime-local value in the salon's time zone as UTC; null if the clocks skip that time. */
export function toApiDateTime(value: string, timeZone: string): string | null {
  const [date, time] = value.split('T');
  return (
    localDateTimeToUtc(date, clockMinutes(time), createPartsFormatter(timeZone))?.toISOString() ??
    null
  );
}

export function toDateTimeLocal(value: string, timeZone: string): string {
  const parts = getDateParts(new Date(value), createPartsFormatter(timeZone));
  return `${dateKeyFor(parts)}T${pad(parts.hour)}:${pad(parts.minute)}`;
}
