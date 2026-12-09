import { ConflictException } from '@nestjs/common';
import * as bcrypt from 'bcryptjs';
import { RegisterUseCase } from './register.use-case';

describe('RegisterUseCase', () => {
  const userRepository = { findByEmail: jest.fn(), create: jest.fn() } as any;
  let useCase: RegisterUseCase;

  beforeEach(() => {
    jest.clearAllMocks();
    useCase = new RegisterUseCase(userRepository);
  });

  it('cria usuário com senha em hash e papel "user"', async () => {
    userRepository.findByEmail.mockResolvedValue(null);
    userRepository.create.mockImplementation(async (data: any) => ({
      ...data,
      _id: { toString: () => 'novo-id' },
    }));

    const result = await useCase.execute({
      email: 'ana@example.com',
      password: 'senha-forte',
      name: 'Ana',
    } as any);

    const saved = userRepository.create.mock.calls[0][0];
    expect(saved.password).not.toBe('senha-forte');
    expect(await bcrypt.compare('senha-forte', saved.password)).toBe(true);
    expect(saved.role).toBe('user');
    expect(result.user).toEqual({ id: 'novo-id', email: 'ana@example.com', name: 'Ana' });
    expect(result.user).not.toHaveProperty('password');
  });

  it('impede cadastro com e-mail já existente', async () => {
    userRepository.findByEmail.mockResolvedValue({ email: 'ana@example.com' });

    await expect(
      useCase.execute({ email: 'ana@example.com', password: 'x', name: 'Ana' } as any),
    ).rejects.toBeInstanceOf(ConflictException);
    expect(userRepository.create).not.toHaveBeenCalled();
  });
});
