import { HeatDeratingRule } from './heat-derating.rule';

const logsWithTemps = (temps: number[]) => temps.map((temperature_c) => ({ temperature_c }) as any);

describe('HeatDeratingRule', () => {
  const rule = new HeatDeratingRule();

  it('sem dados não aplica derating', () => {
    const result = rule.calculate([]);
    expect(result.derating_pct).toBe(0);
    expect(result.message).toContain('Sem dados');
  });

  it('não aplica derating com média abaixo de 25°C', () => {
    const result = rule.calculate(logsWithTemps([20, 22, 24]));
    expect(result.avg_temp).toBe(22);
    expect(result.derating_pct).toBe(0);
  });

  it('aplica 0,4% por grau acima de 25°C', () => {
    const result = rule.calculate(logsWithTemps([30, 30]));
    expect(result.derating_pct).toBe(2);
  });

  it('sinaliza calor extremo quando o pico passa de 35°C', () => {
    const result = rule.calculate(logsWithTemps([28, 36]));
    expect(result.message).toContain('Calor extremo');
    expect(result.derating_pct).toBe(2.8);
  });

  it('ignora leituras sem temperatura', () => {
    const result = rule.calculate(logsWithTemps([NaN, 30]));
    expect(result.avg_temp).toBe(30);
  });
});
