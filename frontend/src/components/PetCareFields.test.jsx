import React, { useState } from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import PetCareFields from './PetCareFields';

const Harness = ({ onChange = () => {} }) => {
  const [value, setValue] = useState({ careRequirements: { timeCommitment: null, careLevel: 'easy' }, specialNeeds: ['需要低脂飲食'] });
  return <PetCareFields {...value} onChange={(next) => { setValue(next); onChange(next); }} />;
};

test('陪伴時間、照顧難度用下拉選單，可以改回「未填」；特殊需求一行一項', () => {
  const onChange = vi.fn();
  render(<Harness onChange={onChange} />);
  const time = screen.getByLabelText('每天需要的陪伴時間');
  const level = screen.getByLabelText('照顧難度');
  expect(time).toHaveValue('');
  expect(level).toHaveValue('easy');

  fireEvent.change(time, { target: { value: 'high' } });
  expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({
    careRequirements: { timeCommitment: 'high', careLevel: 'easy' },
  }));
  fireEvent.change(level, { target: { value: '' } });
  expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({
    careRequirements: { timeCommitment: 'high', careLevel: null },
  }));

  const needs = screen.getByLabelText('特殊需求');
  expect(needs).toHaveValue('需要低脂飲食');
  fireEvent.change(needs, { target: { value: '需要低脂飲食\n' } }); // 打到一半的換行要保留
  expect(needs).toHaveValue('需要低脂飲食\n');
  expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ specialNeeds: ['需要低脂飲食', ''] }));
});
