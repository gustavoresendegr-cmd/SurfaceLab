# frame_cad: gerador de armações com build123d

Gera óculos completos (frente e as duas hastes) como sólidos exatos
(OpenCascade via [build123d](https://build123d.readthedocs.io)), sem Blender.
Sai em STEP (abre como sólido no Fusion 360 e no Onshape), STL e 3MF, com uma
mesa pronta para o Bambu A1.

<p align="center"><img src="../docs/frame_cad/oculos_completo.png" alt="Óculos completos montados, de frente e por trás" width="80%"></p>

<p align="center"><img src="../docs/frame_cad/estilos.png" alt="Os cinco estilos prontos, de frente e em 3/4" width="80%"></p>

## Instalação e uso

```bash
pip install -r requirements-cad.txt
python -m frame_cad --saida saida/wayfarer
python -m frame_cad --saida saida/gatinho --estilo gatinho --a 54 --b 42 --dbl 17
python -m frame_cad --saida saida/encaixe --hinge encaixe-ghc
python -m frame_cad --saida saida/foto --contorno SurfaceLab_contorno.json
python -m frame_cad --saida saida/curta --haste-comprimento 140
```

Cada execução grava na pasta de saída:

| Arquivo | Para quê |
| --- | --- |
| `frente.step` | Sólido editável para ajustes no Fusion 360 ou Onshape |
| `oculos_completo.3mf` | Frente e as duas hastes na mesma mesa, faces visíveis para baixo |
| `frente.3mf`, `frente.stl` | Prontos para o Bambu Studio, com a face visível para baixo |
| `haste_direita.3mf`, `haste_esquerda.3mf` | Cada haste sozinha, face externa para baixo |
| `haste.step` | Haste direita como sólido editável |
| `teste_dobradica_<modelo>.3mf` | Assentos da dobradiça em 3 folgas (0,05, 0,10 e 0,15 mm); 1, 2 e 3 pontos marcam a folga |
| `teste_aro.3mf` | Meio aro com o canal em V, para testar a lente |
| `previa.png` | Imagem rápida de conferência |
| `parametros.json` | Todas as medidas usadas e as observações do gerador |

Todos os campos de `FrontParams` (em `front.py`) viram opções: `--rim-top 6`,
`--depth 6`, `--blend 8` e assim por diante.

## Como a forma é feita

1. **Lente.** Cada estilo é um polígono de controle de uma B-spline fechada
   (`lenses.py`). A curva nunca ondula entre os pontos, e o gerador ajusta a
   escala para a caixa ficar exatamente A × B. Para criar um estilo, basta
   acrescentar uma lista de pontos em `PRESETS`.
2. **Aro.** A abertura é deslocada com largura variável: topo, base, nasal e
   temporal, com transição suave entre elas.
3. **Contorno.** Aros, ponte e charneiras são unidos em 2D, e todo canto
   interno é arredondado com o raio `blend`. É isso que faz a frente parecer
   desenhada, e não montada com blocos.
4. **Sólido.** Extrusão e canal em V em volta de cada abertura (duas transições
   entre a borda e a raiz do canal). A face visível imprime apoiada na placa,
   então as bordas dela levam **chanfro de 45°**: um arredondamento ali começa
   quase na horizontal, as primeiras camadas cedem e deixam uma rebarba viva.
   O chanfro imprime limpo e fica macio depois de uma lixada leve
   (`--front-edge arredondado` volta ao arredondamento). As bordas de trás,
   que ficam por cima na impressão, são arredondadas. Se o OpenCascade
   recusar uma medida, o gerador tenta uma menor e avisa em `observacoes`.
5. **Charneira.** A dobradiça é parafusada na face de trás da frontal, com o
   cilindro logo atrás do canto externo. A face externa da haste fica alinhada
   com a borda da frontal. O gerador alonga a charneira até a aba caber ao lado
   da lente sem tocar na abertura nem no canal, e avisa quanto alongou.
   Os furos são cegos por padrão (`--hinge-holes cegos`), para parafusos
   que não aparecem na frente; com `passantes` eles atravessam e viram
   rebites aparentes.

## Hastes

A haste (`temple.py`) é feita de seções arredondadas, unidas ao longo de uma
linha que segue reta e depois desce atrás da orelha. Na dobradiça, ela tem a
mesma espessura que a frente reserva para ela (`temple_thickness`), e vai
afinando até a orelha. A aba da dobradiça fica num rebaixo na face interna,
com o eixo no mesmo lugar do eixo da frente. Assim a ponta da haste encosta
na frente e trava a abertura em 90°. Os testes conferem que a haste dobra
até 90° sem bater na frente e que não abre além de 90°.

| Opção | Padrão | O que é |
| --- | --- | --- |
| `--haste-comprimento` | 145 mm | Do eixo da dobradiça até a ponta (o número gravado nas hastes) |
| `--haste-dobra` | comprimento − 35 mm | Onde começa a dobra da orelha |
| `--haste-angulo` | 22° | Quanto a ponta desce atrás da orelha |
| `--gravacao` | o tamanho, ex. `52□18 145` | Texto em baixo relevo (0,4 mm) na face interna da haste direita; `""` para não gravar |
| `--gravacao-esquerda` | vazio | Texto na haste esquerda, por exemplo o nome do modelo |

A gravação fica na parte reta da haste, depois do afinamento, e é feita com a
fonte DejaVu Sans Bold (em `fonts/`, licença livre incluída), então sai igual
em qualquer computador. Se o texto não couber, o gerador avisa e não grava.

## Dobradiças

A biblioteca fica em `hinges.json`. Cada modelo tem as medidas do fornecedor,
e os campos ainda não medidos ficam listados em `provisorio`. O gerador avisa
enquanto houver algum. Para cadastrar um modelo novo, copie uma entrada e
troque as medidas.

| Chave | Tipo | Assento |
| --- | --- | --- |
| `sobrepor-6mm` | Chapa com cilindro (estilo Wayfarer) | Rebaixo da aba na face de trás + furos para parafusos |
| `encaixe-ghc` | Duas hastes paralelas | Duas fendas na face de trás |
| `impressa-pino-1.75` | Toda impressa; eixo de filamento 1,75 mm | Uma junta atrás da charneira e um garfo de duas juntas na haste |

**Dobradiça impressa.** Não precisa de peça comprada: a frente ganha uma junta
atrás da charneira e a haste, um garfo de duas juntas. As juntas têm formato
de "estádio" e furo em gota, então imprimem sem suporte. O furo da frente é
justo (1,90 mm) e segura o pino; o da haste é folgado (2,15 mm) e gira.
Depois de imprimir, passe um pedaço de filamento de 1,75 mm pelas três
juntas, corte rente e derreta as pontas com um ferro quente (ou ponha uma
gota de cola), só nas juntas da frente. Use
`--hinge impressa-pino-1.75`. A peça de teste traz três tamanhos de furo.

<p align="center"><img src="../docs/frame_cad/charneira.png" alt="Assento da dobradiça de sobrepor na face de trás da charneira" width="49%">
<img src="../docs/frame_cad/pecas_teste.png" alt="Peças de teste: assentos em 3 folgas e meio aro com canal" width="49%"></p>

**Antes de imprimir a armação inteira:** meça com paquímetro o diâmetro e a
posição dos furos da dobradiça de sobrepor, e a espessura e a largura das
hastes da dobradiça de encaixe. Corrija `hinges.json`, imprima as peças de
teste e escolha a folga que encaixa sem forçar.

## Perfis do Bambu Studio

A pasta [`perfis_bambu/`](../perfis_bambu/LEIA-ME.md) tem o perfil de processo
para armações e os perfis de filamento PLA e PETG para o A1, prontos para
importar em **Arquivo → Importar → Importar configurações**.

## Limites desta versão

- A frente é plana: ainda não tem curva base nem envolvimento lateral.
- As hastes são retas vistas de cima (sem a curva que abraça a cabeça) e não
  têm inclinação pantoscópica.
- Com a dobradiça de sobrepor, a aba precisa de uns 13 mm entre a borda da
  frontal e a lente. Uma armação 52□18 fica com cerca de 151 mm de largura;
  para 140–145 mm, use lente de 48–50 mm.
- O contorno vindo do editor usa a abertura direita como forma da lente; o
  contorno externo desenhado ainda não é usado.
- A interface web (`frame.html`) continua usando o gerador antigo do Blender.

Testes: `python -m pytest tests/test_frame_cad.py` (são pulados se o build123d
não estiver instalado).
