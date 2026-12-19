"""Pure manual risk scenarios. Not a firm rule engine or order authorization."""
from dataclasses import dataclass
from math import ceil, floor, isfinite
from decimal import Decimal, ROUND_FLOOR

@dataclass(frozen=True)
class Trade:
    equity: float
    risk_pct: float
    entry: float
    stop: float
    target: float
    direction: str
    multiplier: float
    cost_bps: float
    extra_cost_per_unit: float
    step: float
    min_units: float
    max_units: float
    open_risk: float
    buffer: float
    win_pct: float
    planned_loss_streak: int = 1

@dataclass(frozen=True)
class Fund:
    initial: float
    balance: float
    daily_base: float
    daily_loss: float | None
    total_loss: float
    drawdown: str  # static, eod, intraday
    peak: float
    cap_at_initial: bool
    official_daily_floor: float | None
    official_total_floor: float | None
    target_profit: float
    best_day: float
    consistency_pct: float | None
    min_days: int
    completed_days: int
    min_trades: int
    closed_trades: int
    max_daily_trades: int | None
    today_trades: int
    remaining_days: int | None # includes today if usable
    max_total_trades: int | None = None
    max_daily_profit: float | None = None
    today_pnl: float = 0.
    historical_breach: bool = False
    min_profitable_days: int = 0
    completed_profitable_days: int = 0
    min_profitable_day_amount: float = 0.

def _finite(obj):
    for value in vars(obj).values():
        if isinstance(value,(int,float)) and not isfinite(value):
            raise ValueError("Sonlu sayılar girin.")

def calculate(t: Trade, f: Fund | None = None):
    _finite(t)
    if min(t.equity,t.entry,t.stop,t.target,t.multiplier,t.step,t.min_units)>0 and 0<t.risk_pct<=100:
        pass
    else: raise ValueError("Sermaye, risk, fiyat, çarpan ve lot adımı pozitif olmalı.")
    if min(t.cost_bps,t.extra_cost_per_unit,t.open_risk,t.buffer,t.max_units)<0 or not 0<=t.win_pct<=100 or t.planned_loss_streak<1:
        raise ValueError("Maliyetler ve limitler geçerli olmalı.")
    sign={"long":1,"short":-1}.get(t.direction)
    if not sign or sign*(t.entry-t.stop)<=0 or sign*(t.target-t.entry)<=0:
        raise ValueError("SL ve TP seçilen yönün doğru tarafında olmalı.")
    if t.max_units and t.max_units<t.min_units: raise ValueError("Azami miktar asgari miktardan küçük.")
    cost=t.entry*t.multiplier*t.cost_bps/10000+t.extra_cost_per_unit
    loss=abs(t.entry-t.stop)*t.multiplier+cost
    reward=abs(t.target-t.entry)*t.multiplier-cost
    risk=t.equity*t.risk_pct/100
    daily=total=None
    blocked=[]; remaining_trades_today=None; remaining_total=None; period_capacity=None
    if f:
        _finite(f)
        if min(f.initial,f.balance,f.daily_base,f.total_loss)<=0 or f.drawdown not in ("static","eod","intraday"):
            raise ValueError("Fon sermayesi ve zarar limitleri pozitif olmalı.")
        if f.daily_loss is not None and f.daily_loss<=0: raise ValueError("Günlük limit pozitif olmalı veya devre dışı.")
        if f.drawdown!="static" and f.peak<f.initial: raise ValueError("Takip eden zirve başlangıç sermayesinden küçük olamaz.")
        if f.drawdown=="intraday" and f.peak<t.equity: raise ValueError("Gün içi zirve mevcut equity'den düşük olamaz.")
        if f.consistency_pct is not None and not 0<f.consistency_pct<=100: raise ValueError("Tutarlılık yüzdesi geçersiz.")
        if min(f.target_profit,f.best_day,f.min_days,f.completed_days,f.min_trades,f.closed_trades,f.today_trades,f.min_profitable_days,f.completed_profitable_days,f.min_profitable_day_amount)<0: raise ValueError("Fon hedefi / sayaçları geçersiz.")
        if any(x is not None and x<0 for x in (f.max_daily_trades,f.remaining_days,f.max_total_trades,f.max_daily_profit)):
            raise ValueError("Fon sınırları negatif olamaz.")
        daily=f.official_daily_floor if f.official_daily_floor is not None else f.daily_base-f.daily_loss if f.daily_loss is not None else None
        total=f.initial-f.total_loss if f.drawdown=="static" else f.peak-f.total_loss
        if f.cap_at_initial and f.drawdown!="static": total=min(total,f.initial)
        if f.official_total_floor is not None: total=f.official_total_floor
        if f.historical_breach: blocked.append("Geçmiş ihlal bildirildi.")
        if any(t.equity<=x for x in (daily,total) if x is not None): blocked.append("Equity zarar tabanına ulaştı veya altında.")
        if f.max_daily_trades is not None: remaining_trades_today=max(0,f.max_daily_trades-f.today_trades)
        if f.max_total_trades is not None: remaining_total=max(0,f.max_total_trades-f.closed_trades)
        if remaining_trades_today==0 or remaining_total==0 or f.remaining_days==0: blocked.append("İşlem / süre sınırı doldu.")
        if f.max_daily_profit is not None and f.today_pnl>=f.max_daily_profit: blocked.append("Günlük kâr sınırı doldu.")
        if f.remaining_days is not None and remaining_trades_today is not None:
            period_capacity=0 if f.remaining_days==0 else remaining_trades_today+max(0,f.remaining_days-1)*f.max_daily_trades
        if remaining_total is not None: period_capacity=min(period_capacity,remaining_total) if period_capacity is not None else remaining_total
    # Reserve open positions' incremental equity-to-stop risk once; not account balance-to-stop.
    room=min([risk-t.open_risk-t.buffer]+[(t.equity-x-t.open_risk-t.buffer)/t.planned_loss_streak for x in (daily,total) if x is not None])
    available=max(0.,room)
    # Strictly stay above loss floors, including when exactly at a lot boundary.
    cap=min(available/loss,t.max_units) if t.max_units else available/loss
    units=float((Decimal(str(cap))/Decimal(str(t.step))).to_integral_value(rounding=ROUND_FLOOR)*Decimal(str(t.step)))
    if f and any(t.equity-t.open_risk-t.buffer-units*loss*t.planned_loss_streak<=x for x in (daily,total) if x is not None):
        units=max(0.,units-t.step)
    # If daily profit is a hard cap, size against the planned TP as well.
    if f and f.max_daily_profit is not None and reward>0:
        cap2=max(0.,(f.max_daily_profit-f.today_pnl)/reward)
        units=min(units,float((Decimal(str(cap2))/Decimal(str(t.step))).to_integral_value(rounding=ROUND_FLOOR)*Decimal(str(t.step))))
    if units<t.min_units or blocked: units=0.
    l=units*loss; w=units*reward; expected=t.win_pct/100*w-(1-t.win_pct/100)*l
    r={"units":units,"loss":l,"win":w,"net_rr":w/l if l else None,"break_even_pct":100*loss/(loss+reward) if reward>0 else None,
       "expected":expected,"risk_budget":risk,"available":available,"daily_floor":daily,"total_floor":total,
       "daily_room":None if daily is None else t.equity-daily,"total_room":None if total is None else t.equity-total,"blocked":blocked,
       "notional":units*t.entry*t.multiplier,"remaining_today":remaining_trades_today,"period_capacity":period_capacity}
    if f:
        target=max(f.target_profit,f.best_day/(f.consistency_pct/100) if f.consistency_pct else 0)
        remaining=max(0.,f.initial+target-f.balance)
        min_trades=max(0,f.min_trades-f.closed_trades);min_days=max(0,f.min_days-f.completed_days)
        wins=ceil(remaining/w) if w>0 else 0 if remaining==0 else None
        mean=ceil(remaining/expected) if expected>0 else 0 if remaining==0 else None
        profit_days=max(0,f.min_profitable_days-f.completed_profitable_days)
        wins_per_profitable_day=max(1,ceil(f.min_profitable_day_amount/w)) if w>0 else None
        qualifying_bound=profit_days*wins_per_profitable_day if wins_per_profitable_day is not None else None
        bound=max(wins,min_trades,min_days,qualifying_bound or 0) if wins is not None else None
        # Fixed-size, unchanged floor scenario, not an allowance after future reset/trailing.
        def streak(x):
            if x is None or not l: return None
            return max(0,ceil(max(0.,x-t.open_risk-t.buffer)/l)-1)
        r.update(target_balance=f.initial+target,remaining_profit=remaining,min_wins=wins,mean_trades=mean,
                 lower_bound_trades=bound,min_days_left=min_days,min_trades_left=min_trades,profitable_days_left=profit_days,wins_per_profitable_day=wins_per_profitable_day,
                 daily_losses=streak(r["daily_room"]),total_losses=streak(r["total_room"]),
                 capacity_conflict=(period_capacity is not None and bound is not None and bound>period_capacity) or
                                   (f.remaining_days is not None and max(min_days,profit_days)>f.remaining_days) or
                                   (profit_days>0 and f.max_daily_profit is not None and f.min_profitable_day_amount>f.max_daily_profit) or
                                   (profit_days>0 and f.max_daily_trades is not None and wins_per_profitable_day is not None and wins_per_profitable_day>f.max_daily_trades),
                 best_share_pct=100*f.best_day/(f.balance-f.initial) if f.balance>f.initial else None)
    return r
