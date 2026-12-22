// Adds a Copy button to the commands. The page works without it.
{
  const steps = document.getElementById('steps')
  if (navigator.clipboard) {
    const button = document.createElement('button')
    button.type = 'button'
    button.textContent = 'Copy commands'
    button.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(steps.textContent)
        button.textContent = 'Copied'
      } catch {
        button.textContent = "Couldn't copy"
      }
      setTimeout(() => { button.textContent = 'Copy commands' }, 2000)
    })
    steps.after(button)
  }
}
