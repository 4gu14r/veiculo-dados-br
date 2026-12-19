# Fontes, proveniência e uso dos dados

## Fonte atualmente implementada

O scraper incluído neste repositório consulta páginas públicas de fichas técnicas do
[FichaCompleta](https://www.fichacompleta.com.br/). A API não possui, neste momento,
integração implementada para consulta de preços FIPE nem integração oficial com fabricantes.

Cada versão coletada passa a registrar:
- o identificador da fonte (atualmente fichacompleta);
- a URL de origem;
- a data da última consulta bem-sucedida.

O histórico de alterações guarda os valores anteriores e posteriores quando uma ficha
técnica muda após uma nova coleta válida.

## Licença do código e direitos sobre os dados

A licença MIT deste repositório se refere ao código-fonte do projeto. Ela não concede,
por si só, autorização para copiar, republicar ou redistribuir conteúdo pertencente a
terceiros.

Antes de ampliar a redistribuição pública dos dados, os mantenedores devem verificar
os termos de uso, avisos de direitos autorais, políticas aplicáveis e eventuais
autorizações da fonte. A existência de uma página acessível publicamente não deve ser
interpretada automaticamente como autorização irrestrita para scraping ou redistribuição.

Este documento não afirma que a fonte concedeu autorização, nem substitui análise
jurídica. Enquanto a verificação estiver pendente, mantenha atribuição clara, frequência
de acesso conservadora e respeite eventuais instruções e restrições publicadas pela fonte.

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
sem uma regra de precedência documentada.
