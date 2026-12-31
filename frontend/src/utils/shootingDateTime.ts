type ShootingDateConditions = {
  date?: string;
  time?: string;
};

export function getShootingDateTime(
  conditions: ShootingDateConditions | null | undefined,
  arrivalOffset: number,
): string | null {

  if (!conditions?.date || !conditions?.time) {
    return null;
  }

  const departure = new Date(
    `${conditions.date}T${conditions.time}:00+09:00`,
  );

  if (Number.isNaN(departure.getTime())) {
    return null;
  }

  const shootingTime = new Date(
    departure.getTime() + arrivalOffset * 60_000,
  );

  return shootingTime.toISOString();
}

export function getStopShootingDateTime(conditions: ShootingDateConditions | null | undefined,
  stop: { shootingDateTimeUtc?: string; arrivalOffset: number }): string | null {
  return stop.shootingDateTimeUtc ?? getShootingDateTime(conditions, stop.arrivalOffset);
}

export function formatStopTime(iso: string): string {
  return new Intl.DateTimeFormat("ja-JP", { timeZone: "Asia/Tokyo", month: "numeric", day: "numeric",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(new Date(iso));
}
