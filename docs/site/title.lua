-- Name each browser tab after the page's heading. Quarto would use the name of the file.
-- If the heading is marked {.human-tested}, show that below it.
function Pandoc(doc)
  local first = doc.blocks[1]
  if first and first.t == "Header" then
    doc.meta.pagetitle = pandoc.utils.stringify(first)
    if first.classes:includes("human-tested") then
      -- Without this, the whole page would look like the label.
      first.classes = first.classes:filter(function(class) return class ~= "human-tested" end)
      local label = pandoc.Span("Human tested", { class = "human-tested", title = "A person has gone through this page" })
      doc.blocks:insert(2, pandoc.Para({ label }))
    end
  end
  return doc
end
