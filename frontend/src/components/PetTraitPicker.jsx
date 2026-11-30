import React from 'react';
import { PET_TRAITS } from '../utils/petFormData';

// 動物建檔與編輯共用的個性標籤選擇（T09）；value 是代碼陣列，onChange 回傳新的陣列
const PetTraitPicker = ({ value = [], onChange }) => {
  const toggle = (trait) => onChange(value.includes(trait) ? value.filter((t) => t !== trait) : [...value, trait]);

  return (
    <div>
      <p id="pet-traits-label" className="block text-sm font-medium text-gray-700 mb-2">個性標籤</p>
      <div role="group" aria-labelledby="pet-traits-label" className="flex flex-wrap gap-2">
        {PET_TRAITS.map(({ value: trait, label }) => {
          const selected = value.includes(trait);
          return (
            <button
              key={trait}
              type="button"
              aria-pressed={selected}
              onClick={() => toggle(trait)}
              className={`px-3 py-1 rounded-full text-sm font-medium transition-colors ${
                selected ? 'bg-primary-600 text-white' : 'bg-gray-200 text-gray-700 hover:bg-gray-300'
              }`}
            >
              {label}
            </button>
          );
        })}
      </div>
    </div>
  );
};

export default PetTraitPicker;
