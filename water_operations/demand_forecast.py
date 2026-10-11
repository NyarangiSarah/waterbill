"""Explainable, interval-aware demand forecasting for nonfinancial planning."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from statistics import median
from .common import DomainError, as_date, volume, decimal_number

@dataclass(frozen=True)
class DailyUsage:
    day: date
    consumption: Decimal
    estimated: bool = False

    def __post_init__(self):
        object.__setattr__(self, 'day', as_date(self.day))
        object.__setattr__(self, 'consumption', volume(self.consumption))

@dataclass(frozen=True)
class ForecastPoint:
    day: date
    forecast: Decimal
    low: Decimal
    high: Decimal
    source_days: int

@dataclass(frozen=True)
class Forecast:
    points: tuple[ForecastPoint, ...]
    method: str
    exclusions: tuple[date, ...]


def clean_usage(rows, *, allow_estimated=False):
    by_date = {}
    excluded = []
    for row in rows:
        if row.day in by_date:
            raise DomainError('duplicate date in forecast history')
        by_date[row.day] = row
    accepted = []
    for day, row in sorted(by_date.items()):
        if row.estimated and not allow_estimated:
            excluded.append(day)
        else:
            accepted.append(row)
    return tuple(accepted), tuple(excluded)


def forecast_moving_median(rows, *, horizon=14, window=28,
                           volatility=Decimal('0.20'), allow_estimated=False):
    if not isinstance(horizon, int) or not 1 <= horizon <= 366:
        raise DomainError('forecast horizon must be 1..366')
    if not isinstance(window, int) or not 3 <= window <= 366:
        raise DomainError('forecast window must be 3..366')
    volatility = decimal_number(volatility, field='volatility')
    if volatility > 3:
        raise DomainError('forecast volatility unsupported')
    accepted, excluded = clean_usage(rows, allow_estimated=allow_estimated)
    if len(accepted) < 3:
        raise DomainError('at least three historic days required')
    recent = accepted[-window:]
    value = volume(Decimal(str(median(r.consumption for r in recent))))
    lower = volume(max(Decimal('0'), value * (1 - volatility)))
    upper = volume(value * (1 + volatility))
    end = max(r.day for r in accepted)
    points = tuple(ForecastPoint(end + timedelta(days=i), value, lower, upper, len(recent))
                   for i in range(1, horizon + 1))
    return Forecast(points, 'moving_median', excluded)


def evaluate_forecast(predicted: Forecast, actual):
    actual_by_day = {row.day: row.consumption for row in actual}
    errors = []
    absolute_percentage = []
    for point in predicted.points:
        if point.day not in actual_by_day:
            continue
        observed = actual_by_day[point.day]
        residual = observed - point.forecast
        errors.append(abs(residual))
        if observed:
            absolute_percentage.append(abs(residual / observed))
    if not errors:
        raise DomainError('no overlapping forecast/actual dates')
    return {
        'observations': len(errors),
        'mae': sum(errors, Decimal('0')) / len(errors),
        'mape': (sum(absolute_percentage, Decimal('0')) / len(absolute_percentage)
                 if absolute_percentage else None),
    }
