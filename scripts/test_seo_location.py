import unittest

from seo_location import extract_known_cities, is_specific_city, normalize_job_location


class JobLocationTests(unittest.TestCase):
    def test_multi_city_location_extracts_only_explicit_known_cities(self):
        self.assertEqual(
            extract_known_cities("Rajasthan / Jaipur / Ajmer / Nearby"),
            ["Jaipur", "Ajmer"],
        )

    def test_state_only_location_does_not_create_a_city(self):
        self.assertEqual(extract_known_cities("Chhattisgarh"), [])

    def test_single_city_and_state_extracts_one_city(self):
        self.assertEqual(extract_known_cities("Jaipur, Rajasthan"), ["Jaipur"])

    def test_state_is_not_a_city(self):
        city, region = normalize_job_location(
            "Chhattisgarh", "Chhattisgarh", "Rajasthan"
        )
        self.assertEqual(city, "")
        self.assertEqual(region, "Chhattisgarh")

    def test_multiple_city_area_is_not_a_single_city(self):
        city, region = normalize_job_location(
            "Rajasthan / Jaipur / Ajmer / Nearby", None, None
        )
        self.assertEqual(city, "")
        self.assertEqual(region, "Rajasthan")

    def test_city_and_state_abbreviations_are_normalized(self):
        city, region = normalize_job_location("Barmer", "Barmer", "RJ")
        self.assertEqual(city, "Barmer")
        self.assertEqual(region, "Rajasthan")

    def test_known_city_corrects_conflicting_region(self):
        city, region = normalize_job_location("Kochi", "Kochi", "Karala")
        self.assertEqual(city, "Kochi")
        self.assertEqual(region, "Kerala")

    def test_single_city_plus_state_is_parsed(self):
        city, region = normalize_job_location("Jaipur, Rajasthan", None, None)
        self.assertEqual(city, "Jaipur")
        self.assertEqual(region, "Rajasthan")

    def test_two_cities_are_not_collapsed_into_one(self):
        city, region = normalize_job_location("Mumbai, Nashik", None, "Maharashtra")
        self.assertEqual(city, "")
        self.assertEqual(region, "Maharashtra")

    def test_known_city_overrides_incorrect_state_value(self):
        city, region = normalize_job_location("Hyderabad", "Hyderabad", "Maharashtra")
        self.assertEqual(city, "Hyderabad")
        self.assertEqual(region, "Telangana")

    def test_bangladesh_city_is_preserved(self):
        city, region = normalize_job_location(
            "Tongi", "Tongi", "Gazipur", inferred_region="Gazipur", country_code="BD"
        )
        self.assertEqual(city, "Tongi")
        self.assertEqual(region, "Gazipur")

    def test_chandigarh_is_a_valid_city(self):
        self.assertTrue(is_specific_city("Chandigarh"))


if __name__ == "__main__":
    unittest.main()
