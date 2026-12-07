// Russian grammatical gender helpers for SimPulse Backend (Node.js)
'use strict';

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

function feedPublished(simOrGender, preview) {
  const clip = String(preview || '').slice(0, 60);
  return pick(
    simOrGender,
    `опубликовал новую запись: «${clip}»`,
    `опубликовала новую запись: «${clip}»`,
    `новая запись в ленте: «${clip}»`
  );
}

function feedCommented(simOrGender, text) {
  return pick(
    simOrGender,
    `прокомментировал ваш пост: «${text}»`,
    `прокомментировала ваш пост: «${text}»`,
    `комментарий к вашему посту: «${text}»`
  );
}

function feedReplied(simOrGender, text) {
  return pick(
    simOrGender,
    `ответил на ваш комментарий: «${text}»`,
    `ответила на ваш комментарий: «${text}»`,
    `ответ на ваш комментарий: «${text}»`
  );
}

module.exports = {
  resolveGender,
  pick,
  feedPublished,
  feedCommented,
  feedReplied,
};
