"""Water balance computations for DMA/non-revenue-water operational reporting."""
from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal
from .common import DomainError, decimal_number, safe_ratio, volume

@dataclass(frozen=True)
class WaterBalance:
    system_input: Decimal
    billed_metered: Decimal
    billed_unmetered: Decimal
    unbilled_authorized: Decimal
    apparent_losses: Decimal
    real_losses: Decimal
    non_revenue_water: Decimal
    non_revenue_share: Decimal | None
    residual: Decimal


def calculate_balance(*, input_volume, billed_metered, billed_unmetered=0,
                      unbilled_authorized=0, apparent_losses=0, real_losses=None):
    supply = volume(input_volume, 'input_volume')
    billed_m = volume(billed_metered, 'billed_metered')
    billed_u = volume(billed_unmetered, 'billed_unmetered')
    authorized = volume(unbilled_authorized, 'unbilled_authorized')
    apparent = volume(apparent_losses, 'apparent_losses')
    consumed = billed_m + billed_u + authorized
    losses = supply - consumed
    if losses < 0:
        raise DomainError('authorized water exceeds system input')
    if apparent > losses:
        raise DomainError('apparent loss exceeds total losses')
    if real_losses is None:
        real = losses - apparent
    else:
        real = volume(real_losses, 'real_losses')
    residual = losses - apparent - real
    nrv = supply - billed_m - billed_u
    return WaterBalance(supply, billed_m, billed_u, authorized, apparent, real,
                        nrv, safe_ratio(nrv, supply), residual)


def compare_balances(previous: WaterBalance, current: WaterBalance):
    return {
        'input_change': current.system_input - previous.system_input,
        'revenue_water_change': (current.billed_metered + current.billed_unmetered)
                                - (previous.billed_metered + previous.billed_unmetered),
        'non_revenue_change': current.non_revenue_water - previous.non_revenue_water,
        'loss_change': (current.apparent_losses + current.real_losses)
                       - (previous.apparent_losses + previous.real_losses),
        'residual_change': current.residual - previous.residual,
    }
