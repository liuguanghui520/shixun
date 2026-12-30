// Fetch the full-resolution vehicle only on demand. The parts form one gzip payload.
window.CSP_DETAIL('Pickup02', Promise.all([0, 1, 2].map(async index => {
  const response = await fetch('./detail/Pickup02.' + index + '.txt');
  if (!response.ok) throw new Error('Pickup02 model part ' + index + ' unavailable');
  return response.text();
})).then(parts => parts.join('')));
