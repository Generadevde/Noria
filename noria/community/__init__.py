"""Comunidade simulada do NÓRIA VIVO (opcional, local, offline).

Tudo aqui vive num banco SQLite separado (``comunidade.noria``) que só contém material publicado e dados
sociais simulados. Nenhum módulo deste pacote abre o banco privado de um projeto: o que é público chega
pela projeção (outbox) feita em ``noria.services.publication``.

Este pacote não usa Qt, para poder rodar em threads de trabalho com conexões próprias.
"""
