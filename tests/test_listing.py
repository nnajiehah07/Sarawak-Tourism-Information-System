import pytest
from app.domain.listing import Accommodation, Attraction, Permit
from app.services.listing_catalogue import ListingCatalogue, SearchCriteria


class FakeStore:
    def __init__(self, items):
        self.items = items

    def load_listings(self):
        return self.items


class FakeLog:
    def record_search(self, *a):
        pass


def home(i, loc=(1.7, 110.4)):
    return Accommodation(i, {"en": f"Home {i}"}, loc)


def test_new_member_label():
    assert home(1).rating_summary()["label"] == "New member"


def test_nearest_match_when_none_exact():
    cat = ListingCatalogue(FakeStore([home(1)]), FakeLog())
    res, exact = cat.find_listings(
        SearchCriteria(near=(3.1, 101.6), radius_km=5)
    )  # far away (KL)
    assert exact is False and len(res) == 1


def test_compare_limit():
    cat = ListingCatalogue(FakeStore([]), FakeLog())
    with pytest.raises(ValueError):
        cat.build_comparison([home(i) for i in range(5)])


def test_permit_status():
    a = Attraction(1, {"en": "Park"}, (1.7, 110.4))
    assert a.permit_status() == "not_needed"
    a.add_permit(Permit("NPWS", 10, "1 day", "apply online", "http://x"))
    assert a.permit_status() == "required"
