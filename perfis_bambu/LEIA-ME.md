# Perfis do Bambu Studio para armações (Bambu Lab A1, bico 0,4 mm)

| Arquivo | Tipo | Baseado em |
| --- | --- | --- |
| `SurfaceLab Armacao 0.08 @A1.json` | Processo | 0.08mm Extra Fine @BBL A1 |
| `SurfaceLab PLA @A1.json` | Filamento | Bambu PLA Basic @BBL A1 (220 °C, mesa 60 °C, ventoinha 100%) |
| `SurfaceLab PETG @A1.json` | Filamento | Bambu PETG Basic @BBL A1 (250 °C, mesa 70 °C, ventoinha 30–40%) |

O processo muda: Arachne, 6 paredes, parede precisa, 7 camadas de topo e 5 de
base, preenchimento 100% monotônico, passar ferro no topo (12%, 0,10 mm,
30 mm/s), costura atrás com costura em chanfro nas paredes externas,
compensação de pé de elefante 0,15 mm, evitar cruzar paredes, parede externa
60 mm/s, interna 120 mm/s, topo 60 mm/s, primeira camada 30 mm/s, sem suporte
e sem brim.

## Como importar

1. No Bambu Studio: **Arquivo → Importar → Importar configurações** e
   selecione os três arquivos `.json`.
2. Escolha a impressora **Bambu Lab A1** com bico de 0,4 mm.
3. Em **Processo**, escolha *SurfaceLab Armacao 0.08 @A1*; em **Filamento**,
   *SurfaceLab PLA @A1* ou *SurfaceLab PETG @A1*. Eles aparecem em
   "Predefinições do usuário".
4. Abra o `oculos_completo.3mf`, use a placa PEI texturizada e fatie.

Os perfis herdam tudo o mais dos perfis oficiais da Bambu, então só os ajustes
acima mudam. Se o seu filamento for de outra marca, escolha o perfil da marca
e aplique só o processo.
