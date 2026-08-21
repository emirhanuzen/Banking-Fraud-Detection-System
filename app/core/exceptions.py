"""Alan (domain) hatalari.

Service katmani HTTP'den bagimsiz kalsin diye HTTPException yerine bu hatalar
firlatilir; router katmani bunlari uygun HTTP durum kodlarina cevirir. Ayni
hatalar Celery worker icinde de anlamlidir.
"""


class FraudDomainError(Exception):
    """Tum alan hatalarinin taban sinifi."""


class AccountNotFoundError(FraudDomainError):
    """Islem yapilmak istenen hesap bulunamadi."""

    def __init__(self, identifier: object) -> None:
        super().__init__(f"Hesap bulunamadi: {identifier}")
        self.identifier = identifier


class AccountFrozenError(FraudDomainError):
    """Donmus hesaba yeni islem yapilamaz."""

    def __init__(self, account_number: str) -> None:
        super().__init__(
            f"'{account_number}' numarali hesap donduruldu; yeni islem yapilamaz."
        )
        self.account_number = account_number


class TransactionNotFoundError(FraudDomainError):
    """Analiz edilmek istenen islem bulunamadi."""

    def __init__(self, transaction_id: int) -> None:
        super().__init__(f"Islem bulunamadi: {transaction_id}")
        self.transaction_id = transaction_id
