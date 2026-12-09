import { UnauthorizedException } from '@nestjs/common';
import { JwtService } from '@nestjs/jwt';
import * as bcrypt from 'bcryptjs';
import { LoginUseCase } from './login.use-case';

describe('LoginUseCase', () => {
  const userRepository = { findByEmail: jest.fn() } as any;
  const jwtService = { sign: jest.fn().mockReturnValue('signed-token') } as unknown as JwtService;
  let useCase: LoginUseCase;

  beforeEach(() => {
    jest.clearAllMocks();
    useCase = new LoginUseCase(userRepository, jwtService);
  });

  it('retorna token e dados do usuário com credenciais válidas', async () => {
    const password = await bcrypt.hash('senha-forte', 4);
    userRepository.findByEmail.mockResolvedValue({
      _id: { toString: () => 'u1' },
      email: 'ana@example.com',
      name: 'Ana',
      role: 'user',
      password,
    });

    const result = await useCase.execute('ana@example.com', 'senha-forte');

    expect(result.access_token).toBe('signed-token');
    expect(result.token_type).toBe('Bearer');
    expect(result.user).toEqual({ id: 'u1', email: 'ana@example.com', name: 'Ana', role: 'user' });
    expect(jwtService.sign).toHaveBeenCalledWith({ sub: 'u1', email: 'ana@example.com', role: 'user' });
  });

  it('rejeita e-mail inexistente', async () => {
    userRepository.findByEmail.mockResolvedValue(null);

    await expect(useCase.execute('x@example.com', 'qualquer')).rejects.toBeInstanceOf(
      UnauthorizedException,
    );
    expect(jwtService.sign).not.toHaveBeenCalled();
  });

  it('rejeita senha incorreta com a mesma mensagem genérica', async () => {
    userRepository.findByEmail.mockResolvedValue({
      _id: 'u1',
      email: 'ana@example.com',
      password: await bcrypt.hash('certa', 4),
    });

    await expect(useCase.execute('ana@example.com', 'errada')).rejects.toThrow('Credenciais inválidas');
  });
});
