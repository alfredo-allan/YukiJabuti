import base64
import os
import sqlite3
import tempfile
import unittest

from sqlalchemy import event

os.environ.setdefault("SECRET_KEY", "test-secret")

from app import create_app
from config import Config
from models import db


def data_url(mime, payload):
    encoded = base64.b64encode(payload).decode("ascii")
    return f"data:{mime};base64,{encoded}"


class TestLimitesUpload(unittest.TestCase):
    def test_limites_e_request_max_cobrem_video_com_expansao_base64(self):
        self.assertEqual(Config.MAX_FOTO_BYTES, 20 * 1024 * 1024)
        self.assertEqual(Config.MAX_VIDEO_BYTES, 100 * 1024 * 1024)
        self.assertEqual(Config.MAX_CONTENT_LENGTH, 140 * 1024 * 1024)

        base64_bytes = 4 * ((Config.MAX_VIDEO_BYTES + 2) // 3)
        data_url_prefix_bytes = len("data:video/mp4;base64,")
        json_allowance_bytes = 1024 * 1024
        self.assertLessEqual(
            base64_bytes + data_url_prefix_bytes + json_allowance_bytes,
            Config.MAX_CONTENT_LENGTH,
        )


class TestMedia(unittest.TestCase):
    def setUp(self):
        self.db_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_file.close()

        class TestConfig(Config):
            SECRET_KEY = "test-secret"
            TESTING = True
            EDITOR_SENHA = "resgate"
            MAX_FOTO_BYTES = 64
            MAX_VIDEO_BYTES = 128
        TestConfig.SQLALCHEMY_DATABASE_URI = f"sqlite:///{self.db_file.name}"

        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        self.token = self.client.post("/api/login", json={"senha": "resgate"}).json["token"]
        headers = {"Authorization": f"Bearer {self.token}"}
        response = self.client.post("/api/jabutis", json={"nome": "Yuki"}, headers=headers)
        self.jabuti_id = response.json["id"]

    def tearDown(self):
        with self.app.app_context():
            db.drop_all()
        os.unlink(self.db_file.name)

    def test_gallery_accepts_webm_and_exposes_type(self):
        media = data_url("video/webm", b"\x1a\x45\xdf\xa3" + b"\x00" * 8)
        response = self.client.post(
            f"/api/jabutis/{self.jabuti_id}/fotos",
            json={"foto": media},
            headers={"Authorization": f"Bearer {self.token}"},
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json["tipo"], "video/webm")
        self.assertEqual(response.json["media_type"], "video/webm")

    def test_rejects_mismatched_signature(self):
        media = data_url("image/png", b"\xff\xd8\xff" + b"\x00" * 8)
        response = self.client.patch(
            f"/api/jabutis/{self.jabuti_id}",
            json={"foto": media},
            headers={"Authorization": f"Bearer {self.token}"},
        )
        self.assertEqual(response.status_code, 400)

    def test_enforces_decoded_photo_limit(self):
        media = data_url("image/jpeg", b"\xff\xd8\xff" + b"x" * 64)
        response = self.client.patch(
            f"/api/jabutis/{self.jabuti_id}",
            json={"foto": media},
            headers={"Authorization": f"Bearer {self.token}"},
        )
        self.assertEqual(response.status_code, 400)

    def test_rejects_video_in_legacy_pet_photo(self):
        media = data_url("video/mp4", b"\x00\x00\x00\x18ftypisom" + b"\x00" * 8)
        response = self.client.patch(
            f"/api/jabutis/{self.jabuti_id}",
            json={"foto": media},
            headers={"Authorization": f"Bearer {self.token}"},
        )
        self.assertEqual(response.status_code, 400)

    def test_record_accepts_video(self):
        media = data_url("video/mp4", b"\x00\x00\x00\x18ftypisom" + b"\x00" * 8)
        response = self.client.post(
            f"/api/jabutis/{self.jabuti_id}/registros",
            json={"foto": media},
            headers={"Authorization": f"Bearer {self.token}"},
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json["foto_tipo"], "video/mp4")

    def test_updates_gallery_caption_without_changing_media_or_date(self):
        media = data_url("video/webm", b"\x1a\x45\xdf\xa3" + b"\x00" * 8)
        headers = {"Authorization": f"Bearer {self.token}"}
        created = self.client.post(
            f"/api/jabutis/{self.jabuti_id}/fotos",
            json={"foto": media, "legenda": "antes", "data": "2026-01-02"},
            headers=headers,
        ).json

        response = self.client.patch(
            f"/api/fotos/{created['id']}",
            json={"caption": "depois"},
            headers=headers,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["legenda"], "depois")
        self.assertEqual(response.json["foto"], created["foto"])
        self.assertEqual(self.client.get(created["foto"]).data, b"\x1a\x45\xdf\xa3" + b"\x00" * 8)
        self.assertEqual(response.json["tipo"], "video/webm")
        self.assertEqual(response.json["data"], "2026-01-02")

    def test_gallery_caption_update_requires_authentication_and_caption(self):
        media = data_url("video/webm", b"\x1a\x45\xdf\xa3" + b"\x00" * 8)
        headers = {"Authorization": f"Bearer {self.token}"}
        created = self.client.post(
            f"/api/jabutis/{self.jabuti_id}/fotos",
            json={"foto": media},
            headers=headers,
        ).json

        unauthorized = self.client.patch(
            f"/api/fotos/{created['id']}", json={"legenda": "novo"}
        )
        missing_caption = self.client.patch(
            f"/api/fotos/{created['id']}", json={}, headers=headers
        )

        self.assertEqual(unauthorized.status_code, 401)
        self.assertEqual(missing_caption.status_code, 400)


class TestMediaPorEndereco(TestMedia):
    """As listas trazem só o endereço; o arquivo vem em uma rota própria."""

    def _headers(self):
        return {"Authorization": f"Bearer {self.token}"}

    def test_galeria_devolve_endereco_e_arquivo(self):
        bruto = b"\x1a\x45\xdf\xa3" + b"\x01" * 50
        criado = self.client.post(f"/api/jabutis/{self.jabuti_id}/fotos",
                                  json={"foto": data_url("video/webm", bruto)}, headers=self._headers()).json
        self.assertEqual(criado["foto"], f"/api/fotos/{criado['id']}/arquivo")
        lista = self.client.get(f"/api/jabutis/{self.jabuti_id}/fotos").json
        self.assertNotIn("base64", str(lista))
        arq = self.client.get(lista[0]["foto"])
        self.assertEqual(arq.status_code, 200)
        self.assertEqual(arq.mimetype, "video/webm")
        self.assertEqual(arq.data, bruto)
        parte = self.client.get(lista[0]["foto"], headers={"Range": "bytes=0-3"})
        self.assertEqual(parte.status_code, 206)
        self.assertEqual(parte.data, bruto[:4])

    def test_jabuti_e_registro_sem_base64_no_json(self):
        foto = data_url("image/jpeg", b"\xff\xd8\xff" + b"\x02" * 20)
        self.client.patch(f"/api/jabutis/{self.jabuti_id}", json={"foto": foto}, headers=self._headers())
        self.client.post(f"/api/jabutis/{self.jabuti_id}/registros", json={"foto": foto}, headers=self._headers())
        j = self.client.get(f"/api/jabutis/{self.jabuti_id}").json
        self.assertNotIn("base64", str(j))
        self.assertTrue(j["foto"].startswith(f"/api/jabutis/{self.jabuti_id}/foto?v="))
        self.assertEqual(self.client.get(j["foto"]).data, b"\xff\xd8\xff" + b"\x02" * 20)
        rf = j["registros"][0]["foto"]
        self.assertEqual(self.client.get(rf).mimetype, "image/jpeg")
        self.assertNotIn("base64", str(self.client.get("/api/jabutis").json))

    def test_trocar_foto_muda_o_endereco(self):
        f1 = data_url("image/jpeg", b"\xff\xd8\xff" + b"\x03" * 5)
        a = self.client.patch(f"/api/jabutis/{self.jabuti_id}", json={"foto": f1}, headers=self._headers()).json["foto"]
        b = self.client.patch(f"/api/jabutis/{self.jabuti_id}", json={"foto": f1}, headers=self._headers()).json["foto"]
        self.assertNotEqual(a, b)

    def test_lista_jabutis_calcula_resumos_com_uma_consulta_em_lote(self):
        headers = self._headers()
        self.client.post(
            f"/api/jabutis/{self.jabuti_id}/registros",
            json={"data": "2024-01-01", "peso_g": 10, "comprimento_cm": 5},
            headers=headers,
        )
        self.client.post(
            f"/api/jabutis/{self.jabuti_id}/registros",
            json={"data": "2024-02-01", "peso_g": 11},
            headers=headers,
        )
        sem_registros = self.client.post(
            "/api/jabutis", json={"nome": "Sem registros"}, headers=headers
        ).json["id"]

        consultas_registros = []

        def capturar_consulta_registros(conn, cursor, statement, params, context, executemany):
            if "from registro" in statement.lower():
                consultas_registros.append(statement)

        with self.app.app_context():
            event.listen(db.engine, "before_cursor_execute", capturar_consulta_registros)
            try:
                resposta = self.client.get("/api/jabutis")
            finally:
                event.remove(db.engine, "before_cursor_execute", capturar_consulta_registros)

        self.assertEqual(len(consultas_registros), 1)
        dados = {jabuti["id"]: jabuti for jabuti in resposta.json}
        self.assertEqual(dados[self.jabuti_id]["total_registros"], 2)
        self.assertEqual(dados[self.jabuti_id]["total_medidas"], 2)
        self.assertEqual(dados[self.jabuti_id]["peso_atual_g"], 11)
        self.assertEqual(dados[self.jabuti_id]["tamanho_atual_cm"], 5)
        self.assertEqual(dados[sem_registros]["total_registros"], 0)
        self.assertEqual(dados[sem_registros]["total_medidas"], 0)
        self.assertIsNone(dados[sem_registros]["peso_atual_g"])

    def test_sem_midia_da_404_e_foto_nula(self):
        j = self.client.get(f"/api/jabutis/{self.jabuti_id}").json
        self.assertIsNone(j["foto"])
        self.assertEqual(self.client.get(f"/api/jabutis/{self.jabuti_id}/foto").status_code, 404)


class TestMigracaoSchemaGaleria(unittest.TestCase):
    def setUp(self):
        self.db_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_file.close()
        media = data_url("image/png", b"\x89PNG\r\n\x1a\nlegacy")

        with sqlite3.connect(self.db_file.name) as connection:
            connection.executescript("""
                CREATE TABLE jabuti (
                    id INTEGER PRIMARY KEY,
                    nome VARCHAR(60) NOT NULL,
                    especie VARCHAR(20) NOT NULL,
                    sexo VARCHAR(20),
                    nascimento DATE,
                    chegada DATE,
                    tutor VARCHAR(60),
                    microchip VARCHAR(40),
                    foto TEXT,
                    foto_tipo VARCHAR(30),
                    foto_versao INTEGER,
                    criado_em DATE
                );
                CREATE TABLE pet_foto (
                    id INTEGER PRIMARY KEY,
                    jabuti_id INTEGER NOT NULL,
                    foto TEXT NOT NULL,
                    foto_tipo VARCHAR(30),
                    legenda VARCHAR(200),
                    data DATE NOT NULL
                );
            """)
            connection.execute(
                "INSERT INTO jabuti (id, nome, especie) VALUES (1, 'Yuki', 'piranga')"
            )
            connection.execute(
                "INSERT INTO pet_foto (id, jabuti_id, foto, foto_tipo, legenda, data) "
                "VALUES (7, 1, ?, 'image/png', 'legada', '2025-11-03')",
                (media,),
            )
            connection.executemany(
                "INSERT INTO pet_foto (id, jabuti_id, foto, legenda, data) "
                "VALUES (?, 1, ?, ?, '2025-11-03')",
                [
                    (8, data_url("image/webp", b"webp"), "tipo inferido"),
                    (9, "legacy-media", "tipo padrão"),
                ],
            )

        class LegacyConfig(Config):
            SECRET_KEY = "test-secret"
            TESTING = True
        LegacyConfig.SQLALCHEMY_DATABASE_URI = f"sqlite:///{self.db_file.name}"

        self.app = create_app(LegacyConfig)
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.drop_all()
        os.unlink(self.db_file.name)

    def test_migrates_gallery_type_and_preserves_legacy_media(self):
        response = self.client.get("/api/jabutis/1/fotos")

        self.assertEqual(response.status_code, 200)
        fotos = {foto["id"]: foto for foto in response.json}
        self.assertEqual(set(fotos), {7, 8, 9})
        self.assertEqual(fotos[7]["tipo"], "image/png")
        self.assertEqual(fotos[8]["tipo"], "image/webp")
        self.assertEqual(fotos[9]["tipo"], "image/jpeg")
        self.assertEqual(fotos[7]["legenda"], "legada")
        self.assertEqual(fotos[7]["data"], "2025-11-03")

        media_response = self.client.get(fotos[7]["foto"])
        self.assertEqual(media_response.status_code, 200)
        self.assertEqual(media_response.data, b"\x89PNG\r\n\x1a\nlegacy")


if __name__ == "__main__":
    unittest.main()
