"""Sample-based real dialog profiles. Library values for absent request fields, never fresh built-in defaults."""
FIR, DF, TF, BQ, DTI, DELAY, RELAY, RATE, ENABLE, RESET = KINDS = (
    'DiscreteFir','DiscreteFilter','DiscreteTransferFcn','BiquadFilter','DiscreteIntegrator',
    'Delay','Relay','RateLimiter','EnabledSubsystem','ResettableSubsystem')
PID='DiscretePIDController'
D,S='double','single'
DIRECT,TRANS,SYM,ANTI,LAT=FIRS=('Direct form','Direct form transposed','Direct form symmetric',
                                 'Direct form antisymmetric','Lattice MA')
I,II,IT,IIT=IIRS=('Direct form I','Direct form II','Direct form I transposed','Direct form II transposed')
FE,BE,TR=METHODS=tuple('Integration: '+s for s in ('Forward Euler','Backward Euler','Trapezoidal'))
AUTO='Inherit: Inherit via internal rule'
SAME='Inherit: Same as input'
SAMPLE='Elements as channels (sample based)'
STATE=dict(StateName='',StateMustResolveToSignalObject='off',StateStorageClass='Auto')
ARITH=dict(OutMin='[]',OutMax='[]',LockScale='off',RndMeth='Floor',SaturateOnIntegerOverflow='off')
IIR=dict(FilterStructure=II,NumeratorSource='Dialog',DenominatorSource='Dialog',InitialStatesSource='Dialog',
         InputProcessing=SAMPLE,ExternalReset='None',a0EqualsOne='off',Numerator='[1]',Denominator='[1 0.5]',
         InitialStates='0',InitialDenominatorStates='0',SampleTime='-1',StateDataTypeStr=SAME,
         MultiplicandDataTypeStr=SAME,NumCoefDataTypeStr=AUTO,DenCoefDataTypeStr=AUTO,
         NumProductDataTypeStr=AUTO,DenProductDataTypeStr=AUTO,NumAccumDataTypeStr=AUTO,DenAccumDataTypeStr=AUTO,
         OutDataTypeStr=AUTO,NumCoefMin='[]',NumCoefMax='[]',DenCoefMin='[]',DenCoefMax='[]',**ARITH)
# Inactive mask fields are carried as well, including fixed-point modes.
SOS=dict(FilterSource='Dialog parameters',CoeffSource='Specify via dialog',IIRFiltStruct=IIT,
         FilterObject='BQF',BiQuadCoeffs='[1 0.3 0.4 1 0.1 0.2]',ScaleValues='1',IC='0',ICnum='0',ICden='0',
         a0Flag='Warning',optimizeScaleValues='on',ScaleValueMode='Specify via input port (g)',
         InputProcessing='Columns as channels (frame based)',roundingMode='Floor',overflowMode='off',
         secondMemoryFracLength='15',scaleValueFracLength='14',denProdOutputFracLength='30',
         denAccumFracLength='30',LockScale='off',allowOverrides='on')
for key,mode,bits in [('stageInput','Same as input',16),('stageOutput','Same as section input',16),
                      ('multiplicand','Same as output',32),('firstCoeff','Same word length as input',16),
                      ('secondCoeff','Same as numerator',16),('prodOutput','Same as input',32),
                      ('accum','Same as product output',32),('memory','Same as accumulator',16),
                      ('output','Same as accumulator',16)]:
    SOS[key+'Mode']=mode
    SOS[key+'WordLength']=str(bits)
    SOS[key+'FracLength']=str(15 if bits==16 else 30)
LIB={
 PID:dict(Controller='PID',Form='Parallel',TimeDomain='Discrete-time',SampleTime='-1',
          IntegratorMethod='Forward Euler',FilterMethod='Forward Euler',P='1',I='1',D='0',N='100',
          UseFilter='on',InitialConditionForIntegrator='0',InitialConditionForFilter='0',
          LimitOutput='off',ExternalReset='none',TrackingMode='off',UseKiTs='off',
          ControllerParametersSource='internal',InitialConditionSource='internal'),
 FIR:dict(FilterStructure=DIRECT,CoefSource='Dialog parameters',InputProcessing=SAMPLE,
          ExternalReset='None',ShowEnablePort='off',Coefficients='[0.5 0.5]',InitialStates='0',
          SampleTime='-1',CoefMin='[]',CoefMax='[]',TapSumDataTypeStr=AUTO,
          CoefDataTypeStr='Inherit: Same word length as input',ProductDataTypeStr=AUTO,
          AccumDataTypeStr=AUTO,StateDataTypeStr='Inherit: Same as accumulator',OutDataTypeStr=SAME,
          RTWStateStorageTypeQualifier='',**ARITH,**STATE),
 DF:IIR, TF:IIR.copy(), BQ:SOS,
 DTI:dict(IntegratorMethod=FE,gainval='1',ExternalReset='none',InitialConditionSource='internal',
          InitialConditionSetting='Auto',InitialCondition='0',LimitOutput='off',UpperSaturationLimit='inf',
          LowerSaturationLimit='-inf',ShowSaturationPort='off',ShowStatePort='off',IgnoreLimit='off',
          SampleTime='-1',OutDataTypeStr=AUTO,RTWStateStorageTypeQualifier='',**ARITH,**STATE),
 DELAY:dict(DelayLengthSource='Dialog',DelayLength='2',DelayLengthUpperLimit='100',
            InitialConditionSource='Dialog',InitialCondition='0',InputProcessing=SAMPLE,ShowEnablePort='off',
            ExternalReset='None',PreventDirectFeedthrough='off',UseCircularBuffer='off',SampleTime='-1',
            DiagnosticForDelayLength='None',RemoveDelayLengthCheckInGeneratedCode='off',
            CodeGenStateStorageTypeQualifier='',**STATE),
 RELAY:dict(OnSwitchValue='eps',OffSwitchValue='eps',OnOutputValue='1',OffOutputValue='0',
            OutDataTypeStr='Inherit: All ports same datatype',ZeroCross='on'),
 RATE:dict(SampleTimeMode='inherited',RisingSlewLimit='1',FallingSlewLimit='-1',
           InitialCondition='0',LinearizeAsGain='on'),
 ENABLE:dict(StatesWhenEnabling='held',OutputWhenDisabled='held',InitialOutput='[]',InitialCondition='0'),
 RESET:dict(ResetTriggerType='rising',InitialCondition='0')}
