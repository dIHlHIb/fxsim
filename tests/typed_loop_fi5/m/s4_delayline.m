% S4 fifilt style: shift-register delay line, 5 taps, y(k)=double(acc)
x = sin((0:3999)'*0.05)*0.9;
T = numerictype(1,16,14);
F = fimath('RoundingMethod','Floor','OverflowAction','Wrap','SumMode','SpecifyPrecision','SumWordLength',24,'SumFractionLength',20,'ProductMode','SpecifyPrecision','ProductWordLength',32,'ProductFractionLength',28);
b = fi([0.1 0.2 0.4 0.2 0.1],1,16,15,F);
u = fi(x,T,F);
y = zeros(numel(u),1);
d = fi(zeros(5,1),T,F);
for k = 1:numel(u)
    d(2:5) = d(1:4);
    d(1) = u(k);
    acc = fi(0,1,24,20,F);
    for j = 1:5
        acc(:) = acc + d(j)*b(j);
    end
    y(k) = double(acc);
end
disp(sum(y));
