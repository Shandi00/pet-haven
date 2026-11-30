import React, { useState } from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import PetTraitPicker from './PetTraitPicker';
import { PET_TRAITS, traitLabel } from '../utils/petFormData';

const Harness = ({ initial = [], onChange = () => {} }) => {
  const [traits, setTraits] = useState(initial);
  return (
    <PetTraitPicker
      value={traits}
      onChange={(next) => { setTraits(next); onChange(next); }}
    />
  );
};

test('列出後端允許的 13 個個性標籤，顯示中文', () => {
  render(<Harness />);
  const group = screen.getByRole('group', { name: '個性標籤' });
  expect(group.querySelectorAll('button')).toHaveLength(13);
  expect(PET_TRAITS.map((t) => t.value)).toEqual([
    'friendly', 'shy', 'playful', 'calm', 'energetic', 'independent', 'social', 'protective', 'gentle',
    'curious', 'loyal', 'active', 'quiet',
  ]);
  expect(screen.getByRole('button', { name: '溫和' })).toBeInTheDocument();
});

test('點一下選取、再點一下取消，用 aria-pressed 標示', () => {
  const onChange = vi.fn();
  render(<Harness initial={['calm']} onChange={onChange} />);
  const calm = screen.getByRole('button', { name: '冷靜' });
  const loyal = screen.getByRole('button', { name: '忠誠' });
  expect(calm).toHaveAttribute('aria-pressed', 'true');
  expect(loyal).toHaveAttribute('aria-pressed', 'false');

  fireEvent.click(loyal);
  expect(onChange).toHaveBeenLastCalledWith(['calm', 'loyal']);
  expect(loyal).toHaveAttribute('aria-pressed', 'true');

  fireEvent.click(calm);
  expect(onChange).toHaveBeenLastCalledWith(['loyal']);
  expect(calm).toHaveAttribute('aria-pressed', 'false');
});

test('traitLabel 把代碼轉成中文，不認得的原樣顯示', () => {
  expect(traitLabel('gentle')).toBe('溫和');
  expect(traitLabel('unknown-trait')).toBe('unknown-trait');
});
