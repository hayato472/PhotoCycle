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