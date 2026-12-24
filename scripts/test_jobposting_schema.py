import ast
import re
import unittest
from pathlib import Path

SOURCE = Path(__file__).with_name("generate_jobs.py").read_text()
TREE = ast.parse(SOURCE)
NODES = [
    node for node in TREE.body
    if isinstance(node, ast.FunctionDef)
    and node.name in {"experience_schema", "education_schema"}
]
NAMESPACE = {"re": re}
exec(compile(ast.Module(body=NODES, type_ignores=[]), "generate_jobs.py", "exec"), NAMESPACE)


class JobPostingSchemaTests(unittest.TestCase):
    def test_experience_range_maps_minimum_months(self):
        self.assertEqual(
            NAMESPACE["experience_schema"]("2-5 Years")["monthsOfExperience"], 24
        )

    def test_fresher_maps_zero_months(self):
        self.assertEqual(
            NAMESPACE["experience_schema"]("Fresher")["monthsOfExperience"], 0
        )

    def test_unknown_experience_is_omitted(self):
        self.assertIsNone(NAMESPACE["experience_schema"]("As per company"))

    def test_graduate_maps_to_bachelor_degree(self):
        self.assertEqual(
            NAMESPACE["education_schema"]("Any Graduate")["credentialCategory"],
            "bachelor degree",
        )

    def test_postgraduate_maps_to_postgraduate_degree(self):
        self.assertEqual(
            NAMESPACE["education_schema"]("Post Graduate / MBA")["credentialCategory"],
            "postgraduate degree",
        )

    def test_unknown_education_is_omitted(self):
        self.assertIsNone(NAMESPACE["education_schema"]("Any"))


if __name__ == "__main__":
    unittest.main()
