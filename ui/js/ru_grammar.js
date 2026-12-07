// Russian grammatical gender helpers for SimPulse Overlay UI
window.SimPulseRu = (function () {
  function resolveGender(simOrGender) {
    const g = (simOrGender && typeof simOrGender === 'object') ? simOrGender.gender : simOrGender;
    if (!g) return 'unknown';
    const s = String(g).trim().toLowerCase();
    if (s === 'female' || s === 'f' || s === 'жен' || s === 'женский') return 'female';
    if (s === 'male' || s === 'm' || s === 'муж' || s === 'мужской') return 'male';
    return 'unknown';
  }

  function pick(simOrGender, maleText, femaleText, neutralText) {
    const g = resolveGender(simOrGender);
    if (g === 'female') return femaleText;
    if (g === 'male') return maleText;
    return neutralText;
  }

  function simLeftLot(sim) {
    const name = (sim && (sim.name || sim.firstName)) || 'Собеседник';
    return pick(sim, `${name} ушёл с участка.`, `${name} ушла с участка.`, 'Собеседник ушёл с участка.');
  }

  function simDepartedTalk(sim) {
    const name = (sim && (sim.name || sim.firstName)) || 'Собеседник';
    return pick(
      sim,
      `${name} ушёл — разговор на участке завершён.`,
      `${name} ушла — разговор на участке завершён.`,
      'Собеседник ушёл — разговор на участке завершён.'
    );
  }

  function callGreeting(caller, activeSim) {
    const cg = resolveGender(caller);
    const ag = resolveGender(activeSim);
    if (cg === 'female' && ag === 'female') return 'Алло! Привет, так рада, что ты взяла трубку. Как ты?';
    if (cg === 'female' && ag === 'male') return 'Алло! Привет, так рада, что ты взял трубку. Как ты?';
    if (cg === 'male' && ag === 'female') return 'Алло! Привет, так рад, что ты взяла трубку. Как ты?';
    if (cg === 'male' && ag === 'male') return 'Алло! Привет, так рад, что ты взял трубку. Как ты?';
    return 'Алло! Привет, здорово, что удалось дозвониться. Как ты?';
  }

  return {
    resolveGender,
    pick,
    simLeftLot,
    simDepartedTalk,
    callGreeting,
  };
})();
