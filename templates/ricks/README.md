# Estilo "Rick's Clips"

Estilo extra (não substitui os outros): bonecos de cabeça branca redonda, contorno preto grosso, roupas coloridas, sobre cenários detalhados com cara de 3D.

- `render_ricks.py`: desenho dos personagens + rig de poses/movimento (andar, correr, pés no chão).
- `backgrounds/`: um cenário por locação, gerado por IA, sem pessoas (9:16).
- `exemplos/`: quadros de teste.
- `Fredoka.ttf`: fonte das legendas (SIL Open Font License).

## Uso

```bash
pip install cairocffi numpy pillow
python render_ricks.py png 1.5 4.6 7.5          # quadros parados
python render_ricks.py vid demo 0 270           # vídeo 30 fps -> rseg_demo.mp4
python render_ricks.py vid demo 0 270 mix.wav   # com áudio
```

Para um short novo: troque a lista `SHOTS` e as funções de cena pelos planos do roteiro e gere um cenário por locação. Legenda: `|` força quebra de linha, palavras em destaque saem em amarelo.
