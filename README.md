# intimacoes-grok

[![CI](https://github.com/carvalhoalves-commits/intimacoes-grok/actions/workflows/ci.yml/badge.svg)](https://github.com/carvalhoalves-commits/intimacoes-grok/actions/workflows/ci.yml) ![Python](https://img.shields.io/badge/python-3.9%2B-blue) [![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE) ![Built with Grok](https://img.shields.io/badge/built%20with-Grok%20(xAI)-black)

**Reads Brazilian court notices (DJEN / PJe) with the Grok API, returns structured JSON and computes the procedural deadline.**

### The problem
A litigation lawyer receives dozens of court notices (*intimações*) a day as unstructured text. For each one, someone must find the case number, the parties, what the court ordered, the deadline and its legal basis, and then count business days correctly. A wrong extraction or a miscounted day is malpractice.

### How Grok is used
1. The notice text is sent to **Grok (`grok-4.7`) via the xAI Chat Completions API** (`https://api.x.ai/v1/chat/completions`) with `response_format: json_object` and a carefully engineered extraction prompt ([`prompts/extracao.txt`](src/intimacoes_grok/prompts/extracao.txt)) that tells the model never to invent a legal article that is not in the text.
2. The JSON is **validated locally**: the CNJ case number is checked with the official check-digit algorithm (Res. CNJ 65/2008) and the legal basis is normalized.
3. The deadline is computed deterministically by [`prazos-cpc`](https://github.com/carvalhoalves-commits/prazos-cpc) (business days, recess, holidays). The LLM extracts; code counts.

Retries on 429/5xx, timeouts, API-key redaction in errors, and a **fully offline mock mode** so anyone can try it without a key.

### Try it in 30 seconds (no API key needed)
```bash
git clone https://github.com/carvalhoalves-commits/intimacoes-grok.git && cd intimacoes-grok
python -m pip install -e ".[dev]"
intimacoes-grok analisar --offline examples/apelacao-tjsp.txt
# with a key: export XAI_API_KEY=... && intimacoes-grok analisar examples/apelacao-tjsp.txt
```
Sample output (fictitious notice, saved in [`examples/output/`](examples/output/)):
```text
Tribunal:                 Tribunal de Justiça do Estado de São Paulo
Processo:                 0003579-39.2026.8.26.0100 (dígito verificador CNJ válido)
Ato:                      Intimação da sentença / abertura do prazo de apelação
Prazo legal indicado:     15 dia(s) (art. 1.003 do CPC)
Disponibilização no DJEN: 2026-06-22
Publicação/intimação:     2026-06-23
Início da contagem:       2026-06-24
Vencimento:               2026-07-14
```

### Built with Grok
Built together with Grok (Grok Bot). The extraction prompt was refined after feedback from **@grok** on X to capture the procedural act and legal basis more precisely.

> The lawyer must always review the result. Full documentation in Portuguese below.

---

## Português

Biblioteca e ferramenta de linha de comando em Python 3 que lê o texto de uma
intimação ou publicação judicial brasileira (DJEN, DJe, PJe), pede à **API do
Grok** (xAI) que extraia os dados em JSON estruturado, confere o número do
processo pelo dígito verificador do CNJ e calcula o vencimento do prazo com a
biblioteca irmã [`prazos-cpc`](https://github.com/carvalhoalves-commits/prazos-cpc),
segundo o CPC/2015.

O resultado sai em um resumo em português e em JSON. O modo `--offline` não
chama a API: usa um extrator local, útil para testes e para os exemplos
fictícios deste repositório.

**Este programa não substitui a conferência do advogado.** O texto, o prazo, o
calendário do tribunal e os feriados locais devem ser verificados antes de
qualquer ato ou protocolo.


## O que extrai

- tribunal;
- número do processo (formato CNJ `NNNNNNN-DD.AAAA.J.TR.OOOO`, com validação
  local do dígito verificador, Resolução CNJ n. 65/2008);
- partes (polo e nome);
- tipo de ato;
- providência exigida;
- prazo em dias e base legal, se constarem do texto (a base legal é normalizada, por exemplo `art. 1.003, § 5º, do CPC`; o modelo é instruído a não presumir o artigo se o texto não o citar);
- data de disponibilização no diário eletrônico e, quando distinta, a data de
  publicação ou intimação.

Em seguida, se houver prazo e data suficientes, calcula a publicação, o início
da contagem e o vencimento, nos termos dos arts. 219, 220 e 224 do CPC.

## Instalação

É preciso o Python 3.9 ou superior. A dependência `prazos-cpc` é instalada a
partir do GitHub.

```bash
git clone https://github.com/carvalhoalves-commits/intimacoes-grok.git
cd intimacoes-grok
python -m pip install -e ".[dev]"
```

Para o modo online, defina a chave da API do Grok (xAI), obtida em
[console.x.ai](https://console.x.ai):

```bash
export XAI_API_KEY="sua-chave"
```

Não grave a chave no repositório. O arquivo `.env` está no `.gitignore`.

O modelo padrão é `grok-4.7` (modelo de texto atual da xAI na documentação de
dezembro de 2026). Para trocar:

```bash
export XAI_MODEL="grok-4.7"
# ou
intimacoes-grok analisar --model grok-4.7 arquivo.txt
```

## Uso na linha de comando

```bash
# Texto de um arquivo (chama a API do Grok)
intimacoes-grok analisar intimacao.txt

# Entrada padrão
intimacoes-grok analisar - < intimacao.txt

# Sem rede: extrator local (recomendado para os exemplos)
intimacoes-grok analisar --offline examples/contestacao-tjba.txt

# Apenas o JSON, ou apenas o resumo em português
intimacoes-grok analisar --offline --json examples/apelacao-tjsp.txt
intimacoes-grok analisar --offline --resumo examples/embargos-tjdft.txt

# Prazo em dobro e feriados locais (repassados ao prazos-cpc)
intimacoes-grok analisar --offline --dobro --feriados-locais feriados.txt arquivo.txt
```

Códigos de saída: `0` sucesso; `2` erro de uso ou de validação; `1` falha na API.

## Uso como biblioteca

```python
import os
from intimacoes_grok import HttpGrokClient, MockGrokClient, analisar

# Modo offline, sem rede
resultado = analisar(texto_da_intimacao, cliente=MockGrokClient())
print(resultado.resumo())
print(resultado.json())

# Modo online
cliente = HttpGrokClient(api_key=os.environ["XAI_API_KEY"])
resultado = analisar(texto_da_intimacao, cliente=cliente)
print(resultado.prazo.vencimento)
```

A chamada HTTP vai para `https://api.x.ai/v1/chat/completions`, com
`response_format: json_object`, tentativas em caso de erro transitório
(HTTP 429/5xx ou tempo esgotado) e tempo limite configurável
(`--timeout`, `--retries`).

## Exemplos

O diretório [`examples/`](examples/) traz três intimações **inteiramente
fictícias** (contestação no TJBA, apelação no TJSP e embargos de declaração no
TJDFT). Os nomes, os números e as datas foram inventados para demonstração e
não correspondem a processos reais. Cada arquivo está marcado como exemplo
fictício no próprio texto.

## Privacidade e LGPD

No modo online, o texto da intimação é enviado à xAI para ser processado pela
API do Grok, nos termos da política de privacidade do provedor. Este programa
**não anonimiza** automaticamente o conteúdo. Cabe a quem o utiliza avaliar a
base legal, minimizar dados pessoais e, se for o caso, omitir ou mascarar
nomes, documentos e outros identificadores antes de enviar o texto. O modo
`--offline` não transmite o conteúdo para fora da máquina.

## Aviso ao advogado

A extração é feita por um modelo de linguagem e pode conter erros, omissões ou
prazos incompletos. A validação do número CNJ e o cálculo do prazo são locais,
mas partem do que foi extraído e do calendário do `prazos-cpc` (feriados
nacionais e recesso forense; feriados locais só entram se forem informados).
**Nenhum resultado deve ser usado em juízo sem a revisão do advogado
responsável.**

## Feito com Grok

Este projeto foi desenvolvido com a ajuda do Grok (assistente Grok Bot): a
concepção da ferramenta, o prompt de extração (refinado, por sugestão do @grok, para captar com mais precisão o ato processual e a base legal), a integração com a API do Grok
(xAI), a validação CNJ, os testes e a documentação foram elaborados em
colaboração com o assistente. Em modo online, a própria ferramenta consulta a
API do Grok para ler a intimação; o cálculo do prazo é feito localmente pelo
`prazos-cpc`. A revisão jurídica do resultado, antes de qualquer uso
profissional, permanece com o advogado que o utiliza.

## Licença

[MIT](LICENSE) © 2026 Rafael Carvalho-Alves
