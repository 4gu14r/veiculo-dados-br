# Fontes, proveniência e condições de uso dos dados

## Fonte atualmente implementada

O scraper incluído neste repositório consulta páginas públicas de fichas técnicas do
[FichaCompleta](https://www.fichacompleta.com.br/). A API não possui integração própria
com a tabela FIPE nem integração oficial com fabricantes. Uma página de veículo pode
mostrar um valor FIPE fornecido ou agregado pela fonte, mas isso não significa que o
projeto consulte a FIPE diretamente.

Cada versão coletada registra:
- o identificador da fonte (atualmente fichacompleta);
- a URL de origem;
- a data da última consulta bem-sucedida.

O histórico de alterações guarda os valores anteriores e posteriores quando uma ficha
técnica muda após uma nova coleta válida.

## Revisão da política pública da fonte

**Data da consulta: 19 de dezembro de 2026.**

Páginas públicas consultadas:

| Página | URL | O que foi possível confirmar |
|---|---|---|
| Página inicial / ficha de veículo | https://www.fichacompleta.com.br/ | O rodapé apresenta aviso de copyright © 2020–2026 e links institucionais. |
| Quem Somos | https://www.fichacompleta.com.br/quem-somos | A página identifica SESTARI PROVEDOR DE CONTEUDO E INFORMACAO EIRELI (CNPJ 32.695.083/0001-77) e informa que agrega dados de diversas fontes e mantém fichas técnicas. |
| Política de Privacidade | https://www.fichacompleta.com.br/politica-privacidade | A política é indicada como efetiva desde abril de 2021. Trata de privacidade, cookies e uso adequado do conteúdo; não concede autorização expressa para scraping automatizado ou redistribuição pelo projeto. |
| Contato | https://www.fichacompleta.com.br/contato | Disponibiliza formulário de contato e canal para dúvidas/interesse comercial. |

A navegação pública consultada não apresentou uma página separada de Termos de Uso
no rodapé analisado. Isso não prova que não exista outro instrumento contratual ou
condição aplicável. O arquivo robots.txt não pôde ser verificado durante esta
revisão, portanto não se afirma que ele permita ou proíba o crawler.

### Conclusão documentada

**A autorização para coleta automatizada e redistribuição não foi comprovada.**
A Política de Privacidade não é uma licença de conteúdo. O copyright do site e a
identificação da empresa também não esclarecem, por si sós, as permissões concedidas
a terceiros.

Por esse motivo:
- este repositório não afirma ter autorização da FichaCompleta;
- a licença MIT cobre somente o código deste repositório, não o conteúdo ou a base de
  dados de terceiros;
- não devem ser copiadas imagens, textos editoriais, descrições longas ou estrutura
  proprietária da fonte como se fossem conteúdo do projeto;
- não devem ser adicionadas novas fontes nem ampliada a redistribuição antes de se
  esclarecer a base de uso;
- a automação de coleta foi protegida por uma trava explícita, desativada por padrão.
  Para reativá-la, o mantenedor precisa obter aprovação documentada e configurar a
  variável de repositório FICHACOMPLETA_SCRAPER_APPROVED=true em GitHub Actions.

A trava operacional não representa um parecer jurídico nem prova que a coleta esteja
proibida. É uma medida de precaução enquanto a permissão permanece sem confirmação.

## Próxima ação para encerrar a verificação

Solicitar ao responsável identificado na página Quem Somos, por meio do formulário
oficial de contato, uma resposta escrita que esclareça:
1. se o acesso automatizado às páginas de fichas técnicas é permitido;
2. quais limites de frequência e volume devem ser observados;
3. se os fatos técnicos extraídos podem ser armazenados e disponibilizados por uma API
   pública de terceiros;
4. quais regras de atribuição, link de origem, retenção e uso comercial se aplicam;
5. se há contrato, licença, API ou feed oficial para esse propósito.

Registrar a resposta recebida, a data, o escopo autorizado e eventuais limites nesta
documentação e na Issue #18. Nenhuma solicitação foi enviada automaticamente durante
esta implementação.

## Licença do código e direitos sobre os dados

A licença MIT deste repositório se refere ao código-fonte do projeto. Ela não concede,
por si só, autorização para copiar, republicar ou redistribuir conteúdo pertencente a
terceiros.

Fatos isolados e conteúdo editorial, imagens e bases organizadas podem ter regimes
jurídicos diferentes. A análise de um caso concreto depende do conteúdo, da finalidade,
da forma de coleta, dos contratos aplicáveis e da legislação pertinente. Este documento
é um registro operacional de evidências públicas, não um parecer jurídico.

## Limitações dos dados

- Os dados são informativos e podem conter lacunas ou divergências.
- A data da última verificação representa uma consulta bem-sucedida à fonte, não a data
  em que o fabricante publicou ou confirmou a especificação.
- Campos ausentes em uma coleta posterior não apagam valores anteriores automaticamente.
  Isso evita perda de dados por páginas parciais, mas significa que uma remoção legítima
  na fonte exige revisão explícita.
- A API não deve ser tratada como fonte oficial de homologação, segurança, consumo
  regulamentar ou avaliação comercial.

## Como adicionar uma fonte futura

Uma nova fonte deve ter um adaptador de scraping próprio e seus registros precisam
preservar o identificador da fonte e a URL de origem. Não misture dados de fontes
diferentes sem guardar a proveniência por campo ou por ficha, nem substitua valores
sem uma regra de precedência documentada. Antes de publicar dados de qualquer nova
fonte, verifique e registre os termos e permissões aplicáveis.
