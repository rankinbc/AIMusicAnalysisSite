"""SPECTR Arrange — worker-side helpers (PRPs/archive/2026-11-25_arrange-m1-m3.md, Phase C).

``schema``   Pydantic ``ArrangerReply`` (the Arranger prompt's output contract)
``prompt``   Arranger prompt loader (frontmatter version / model pin)
``context``  song map + chat history -> the Arranger's cached context + user turn
``persist``  idempotent row writes for prep / proposals / messages / renders

The DSP lives in ``audio_analysis.arrange``; nothing here imports it.
"""
