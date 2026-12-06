# 🐢 Yuki Jabuti — API (back-end)

API em **Flask + SQLite** do diário da Yuki. Hospedagem: **PythonAnywhere**.
O front-end fica em outro repositório (`yukijabuti-frontend`, na Vercel).

## Estrutura

```
app.py                  cria a aplicação, CORS e tratamento de erros
config.py               configurações (banco, CORS, espécie padrão)
models.py               tabelas Jabuti e Registro
routes.py               rotas /api/...
wsgi_pythonanywhere.py  modelo do arquivo WSGI
```

## Rodar no computador

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
SECRET_KEY=dev python app.py   # http://localhost:5000/api/saude
```

## Login da tutora

Ler é público (quem recebe o link vê o diário). Criar, alterar e apagar exigem um token
no cabeçalho `Authorization: Bearer ...`.

- No primeiro acesso a tutora cria a senha (`POST /api/senha`); ela fica com hash no banco.
  Depois disso essa rota fica bloqueada — crie a senha logo depois do deploy.
- `POST /api/login` devolve o token. Depois de 5 senhas erradas, aquele IP espera 15 minutos.
- `PUT /api/senha` troca a senha e desloga os outros aparelhos.
- Esqueceu? Defina `EDITOR_SENHA` (senha de resgate) no WSGI, entre com ela e troque a senha em Ajustes.
- Trocar `SECRET_KEY` desloga todos os aparelhos.

## Rotas

| Método | Rota | O que faz |
|---|---|---|
| GET | /api/saude | teste rápido |
| POST | /api/senha | primeiro acesso: cria a senha (`senha`) → `token` |
| PUT | /api/senha | troca a senha (pede token) → `token` novo |
| POST | /api/login | `senha` → `token` da tutora |
| GET | /api/sessao | `editora` (token válido?) e `senha_criada` |
| GET | /api/config | espécies aceitas e espécie padrão |
| GET | /api/jabutis | lista os jabutis |
| POST | /api/jabutis | cria (`nome`, `especie`, `sexo`, `nascimento`, `chegada`, `tutor`, `microchip`, `foto`) |
| GET | /api/jabutis/:id | jabuti com todos os registros |
| PATCH | /api/jabutis/:id | altera só os campos enviados (ex.: nova foto) |
| DELETE | /api/jabutis/:id | apaga jabuti e registros |
| POST | /api/jabutis/:id/registros | dia/medida: `data, peso_g, comprimento_cm, comeu, banho, sol, humor, observacao, foto` |
| GET | /api/jabutis/:id/fotos | galeria pública do jabuti |
| POST | /api/jabutis/:id/fotos | adiciona mídia à galeria (`foto`/`imagem`, `legenda`, `data`) |
| PATCH | /api/fotos/:id | altera somente a descrição (`legenda` ou `caption`) |
| DELETE | /api/registros/:id | apaga um registro |
| DELETE | /api/fotos/:id | apaga uma mídia da galeria |
| GET | /api/jabutis/:id/foto | arquivo da foto da carteirinha |
| GET | /api/registros/:id/foto | arquivo da foto/vídeo de um registro |
| GET | /api/fotos/:id/arquivo | arquivo de uma mídia da galeria (aceita `Range`, para vídeo) |

POST, PATCH e DELETE pedem o token da tutora (sem ele: 401).

`especie`: `piranga` (padrão), `tinga` ou `outra`. Os campos `foto` aceitam data URLs
JPEG, PNG, GIF e WebP de até **20 MiB decodificados**. A galeria e `Registro.foto`
também aceitam vídeos MP4, WebM e MOV (`video/quicktime`) de até **100 MiB decodificados**.
O MIME declarado precisa corresponder à assinatura do arquivo; base64 inválido e conteúdo
malformado são rejeitados.

**Nas respostas, `foto` é o endereço do arquivo** (ex.: `/api/fotos/12/arquivo`), nunca o
base64. O front junta esse caminho com `NEXT_PUBLIC_API_URL`. Assim as listas ficam leves e
cada foto ou vídeo só é baixado quando aparece na tela. A lista de jabutis calcula totais e
medidas atuais em lote, sem buscar os registros separadamente para cada jabuti. `foto_tipo`
(ou `tipo` na galeria) diz se é imagem ou vídeo; `foto: null` quando não há mídia.

## Deploy no PythonAnywhere

1. Console **Bash**: `git clone <seu-repo> yukijabuti-backend`
2. `mkvirtualenv yuki --python=python3.10` e `pip install -r yukijabuti-backend/requirements.txt`
3. Aba **Web** → *Add a new web app* → *Manual configuration* → Python 3.10
4. **Virtualenv**: `/home/SEUUSUARIO/.virtualenvs/yuki`
5. Cole o conteúdo de `wsgi_pythonanywhere.py` no arquivo WSGI, ajustando usuário e domínio da Vercel
6. **Reload** e teste `https://SEUUSUARIO.pythonanywhere.com/api/saude`

O startup chama `create_all()` e aplica apenas `ALTER TABLE` para colunas novas (`foto_tipo`,
os campos de mídia de `Registro` e `tipo` da galeria); não apaga nem recria o banco existente.
Para linhas antigas da galeria, `tipo` é recuperado de `foto_tipo` ou do prefixo da data URL,
usando `image/jpeg` apenas como fallback. A tabela de galeria é criada automaticamente.
O limite HTTP do Flask é 140 MiB: 100 MiB de vídeo viram cerca de 133,34 MiB em base64,
com espaço adicional para data URL e JSON. O plano gratuito do PythonAnywhere oferece
512 MB de disco compartilhado; cada mídia ocupa aproximadamente 4/3 do tamanho original
no SQLite, então vídeos grandes podem consumir rapidamente a cota total. O limite do Flask
não altera o limite do proxy do PythonAnywhere: confirme que o serviço aceita requests de
pelo menos 140 MiB antes de depender desses uploads em produção. Se o proxy rejeitar antes
de chegar ao Flask, será necessário reduzir o limite ou usar uma hospedagem que aceite
requests maiores. O Flask responderá HTTP 413 quando seu próprio limite for excedido.
