from unittest import TestCase

from app.main import app
from fastapi.testclient import TestClient


class LessonTest(TestCase):
    client = TestClient(app)
    path = "/v1/lessons/forces/prediction"

    def test_questions_depend_on_the_prediction(self):
        for language in ("en", "hi"):
            questions = set()
            for answer in ("truck", "bike", "equal"):
                response = self.client.post(
                    self.path, json={"language": language, "answer": answer}
                )
                self.assertEqual(response.status_code, 200)
                questions.add(response.json()["question"])
            self.assertEqual(len(questions), 3)

    def test_unknown_prediction(self):
        response = self.client.post(
            self.path, json={"language": "en", "answer": "other"}
        )
        self.assertEqual(response.status_code, 422)
