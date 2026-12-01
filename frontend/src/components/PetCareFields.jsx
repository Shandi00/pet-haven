import React from 'react';
import { CARE_LEVEL_OPTIONS, TIME_COMMITMENT_OPTIONS } from '../utils/petFormData';

// 動物建檔與編輯共用：每天需要的陪伴時間、照顧難度、特殊需求（2026-12-01）。
// 陪伴時間對應認養者「每天能陪多久」、照顧難度對應「養過寵物嗎」，都會影響 Top 3；未填（null）時計分給預設分。
// onChange 收到 { careRequirements, specialNeeds }；specialNeeds 一行一項，空白行送出時才去掉
const PetCareFields = ({ careRequirements, specialNeeds = [], onChange }) => {
  const care = careRequirements || {};
  const setCare = (key, value) => onChange({
    careRequirements: { timeCommitment: care.timeCommitment ?? null, careLevel: care.careLevel ?? null, [key]: value || null },
    specialNeeds,
  });

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <label htmlFor="pet-time-commitment" className="block text-sm font-medium text-gray-700 mb-2">每天需要的陪伴時間</label>
          <select id="pet-time-commitment" value={care.timeCommitment || ''} onChange={(e) => setCare('timeCommitment', e.target.value)} className="input-field">
            <option value="">未填</option>
            {TIME_COMMITMENT_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="pet-care-level" className="block text-sm font-medium text-gray-700 mb-2">照顧難度</label>
          <select id="pet-care-level" value={care.careLevel || ''} onChange={(e) => setCare('careLevel', e.target.value)} className="input-field">
            <option value="">未填</option>
            {CARE_LEVEL_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        </div>
      </div>
      <div>
        <label htmlFor="pet-special-needs" className="block text-sm font-medium text-gray-700 mb-2">特殊需求</label>
        <textarea
          id="pet-special-needs"
          rows={3}
          maxLength={300}
          value={specialNeeds.join('\n')}
          onChange={(e) => onChange({ careRequirements: care, specialNeeds: e.target.value.split('\n') })}
          className="input-field"
          placeholder={'一行一項，例如：\n需要低脂飲食\n長毛品種，需要每天梳毛'}
        />
        <p className="mt-1 text-xs text-gray-500">沒有可以留空。新手認養者的推薦會把有特殊需求的毛孩排後面一點。</p>
      </div>
    </div>
  );
};

export default PetCareFields;
