"""Sample listings for the demo (Nicholina)."""

from types import SimpleNamespace
from app.domain.listing import (
    Accommodation,
    TransportService,
    DiningOutlet,
    Attraction,
    Permit,
)


def _reviews(*stars):
    return [SimpleNamespace(stars=s, status="Published") for s in stars]


def build_listings():
    items = [
        Accommodation(
            1,
            {"en": "Bako Homestay", "ms": "Inap Desa Bako", "zh": "哥打民宿"},
            (1.72, 110.45),
            type="Homestay",
            units=4,
            accessibility_features=["ramp"],
            reservation_ref="R1",
        ),
        Accommodation(
            2,
            {
                "en": "Kuching Riverside Hotel",
                "ms": "Hotel Tepi Sungai Kuching",
                "zh": "古晋河畔酒店",
            },
            (1.5535, 110.3593),
            type="Hotel",
            units=80,
            accessibility_features=["ramp", "lift"],
            reservation_ref="R2",
        ),
        Accommodation(
            3,
            {"en": "Santubong Resort", "ms": "Resort Santubong", "zh": "山都望度假村"},
            (1.73, 110.33),
            type="Resort",
            units=40,
        ),
        Accommodation(
            4,
            {"en": "Miri City Guesthouse", "ms": "Rumah Tamu Miri", "zh": "美里客栈"},
            (4.3995, 113.9914),
            type="Guesthouse",
            units=10,
        ),
        TransportService(
            5,
            {
                "en": "Kuching-Bako Boat",
                "ms": "Bot Kuching-Bako",
                "zh": "古晋至哥打boat",
            },
            (1.60, 110.40),
            mode="Boat",
            routes=["Kuching - Bako"],
            fare=25.0,
            reservation_ref="T1",
        ),
        DiningOutlet(
            6,
            {
                "en": "Kuching Laksa Stall",
                "ms": "Gerai Laksa Kuching",
                "zh": "古晋叻沙摊",
            },
            (1.5560, 110.3470),
            cuisine="Sarawak Laksa",
            dietary_info=["halal"],
            price_range=(6, 12),
            hours="7am-2pm",
        ),
        Attraction(
            7,
            {
                "en": "Bako National Park",
                "ms": "Taman Negara Bako",
                "zh": "哥打国家公园",
            },
            (1.7167, 110.4500),
            opening_hours="8am-5pm",
            advisories="Bring water and insect repellent",
        ),
        Attraction(
            8,
            {"en": "Kuching Waterfront", "ms": "Pesisir Kuching", "zh": "古晋河滨"},
            (1.5575, 110.3445),
            opening_hours="Open 24 hours",
        ),
    ]
    items[6].add_permit(
        Permit(
            "Sarawak Forestry",
            20.0,
            "Same day",
            "Book online, pay at the park office",
            "https://example.com/permit",
        )
    )
    for item, stars in zip(items, [(5, 4), (4,), (), (), (5,), (4, 4, 5), (5, 5), ()]):
        item.recalculate_rating(_reviews(*stars))
    return items


class SampleStore:
    """Stand-in for DataStore until load_listings() exists."""

    def __init__(self):
        self._items = build_listings()

    def load_listings(self):
        return self._items


class NoLog:
    """Stand-in for ActivityLog."""

    def record_search(self, *args):
        pass
