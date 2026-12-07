% S1 FIR direct form, 15 taps, fi(0,1,32,29,F) constructor with numeric args
x = sin((0:3999)'*0.05)*0.9;
T = numerictype(1,16,14);
F = fimath('RoundingMethod','Floor','OverflowAction','Wrap','SumMode','SpecifyPrecision','SumWordLength',32,'SumFractionLength',29,'ProductMode','SpecifyPrecision','ProductWordLength',32,'ProductFractionLength',29);
b = fi((1:15)/120,1,16,15,F);
u = fi(x,T,F);
N = numel(u);
y = zeros(N,1);
for n = 15:N
    acc = fi(0,1,32,29,F);
    for j = 1:15
        acc(:) = acc + u(n-j+1)*b(j);
    end
    y(n) = double(acc);
end
disp(sum(y));
