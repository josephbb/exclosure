-- Name each browser tab after the page's heading. Quarto would use the name of the file.
function Pandoc(doc)
  local first = doc.blocks[1]
  if first and first.t == "Header" then
    doc.meta.pagetitle = pandoc.utils.stringify(first)
  end
  return doc
end
