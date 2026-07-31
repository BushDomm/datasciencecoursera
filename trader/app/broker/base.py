"""Broker adapter interface. Implementations: RobinhoodMCPBroker (live), DryRunBroker (simulated)."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class Quote:
    symbol: str
    price: float
    prev_close: float | None = None


@dataclass
class OrderResult:
    order_id: str
    symbol: str
    side: str            # buy | sell
    order_type: str      # market | limit | stop
    qty: int
    status: str          # submitted | filled | cancelled | rejected
    filled_price: float | None = None
    raw: dict = field(default_factory=dict)


@dataclass
class BrokerPosition:
    symbol: str
    qty: float
    avg_price: float


@dataclass
class AccountState:
    equity: float
    cash: float
    buying_power: float


class BrokerAdapter(ABC):
    """All prices are per-share USD; qty is whole shares."""

    name: str = "abstract"

    @abstractmethod
    def is_connected(self) -> bool: ...

    @abstractmethod
    def get_account(self) -> AccountState: ...

    @abstractmethod
    def get_positions(self) -> list[BrokerPosition]: ...

    @abstractmethod
    def get_quote(self, symbol: str) -> Quote: ...

    @abstractmethod
    def place_limit_buy(self, symbol: str, qty: int, limit_price: float) -> OrderResult: ...

    @abstractmethod
    def place_limit_sell(self, symbol: str, qty: int, limit_price: float) -> OrderResult: ...

    @abstractmethod
    def place_stop_sell(self, symbol: str, qty: int, stop_price: float) -> OrderResult: ...

    @abstractmethod
    def place_market_sell(self, symbol: str, qty: int) -> OrderResult: ...

    @abstractmethod
    def get_order_status(self, order_id: str) -> OrderResult: ...

    @abstractmethod
    def cancel_order(self, order_id: str) -> bool: ...
